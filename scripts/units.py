#!/usr/bin/env python3
"""Fetch public StudyInMY rental candidates and photo manifests."""
import argparse
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import sqlite3
from statistics import median
from urllib.error import HTTPError
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen
from uuid import UUID
from publish_log import tracked_units

PROD = "https://app.studyinmy.com"
PHOTO_HOSTS = {"app.studyinmy.com", "studyinmy-dev.s3.ap-east-1.amazonaws.com"}
PHOTO_FORMATS = {
    "image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp",
    "image/gif": ".gif", "image/heic": ".heic", "image/avif": ".avif",
}
MAX_PHOTO_BYTES = 30 * 1024 * 1024


def fetch(path):
    request = Request(PROD + path, headers={"Accept": "application/json"})
    try:
        with urlopen(request, timeout=25) as response:
            payload = json.load(response)
    except HTTPError as error:
        delay = error.headers.get("Retry-After") if error.code == 429 else None
        retry = f" (Retry-After: {delay})" if delay else ""
        raise ValueError(f"GET {path}: HTTP {error.code}{retry}") from error
    if payload.get("success") is not True:
        raise ValueError("API did not report success")
    return payload


def positive_number(raw):
    try:
        value = Decimal(str(raw))
    except InvalidOperation:
        return None
    return value if value.is_finite() and value > 0 else None


def price(unit):
    return positive_number(unit.get("rent_price_monthly"))


def available_date(unit):
    try:
        return date.fromisoformat(str(unit.get("available_date") or "").replace("/", "-"))
    except ValueError:
        return None


def summarize(unit):
    keys = ("id", "unit_type", "status", "layout", "area_sqm", "community",
            "rent_price_monthly", "furnishing_status", "available_date",
            "minimum_lease_term_months", "is_verified", "negotiable")
    return {key: unit.get(key) for key in keys}


def group(unit):
    layout = unit.get("layout") or {}
    return ((unit.get("community") or {}).get("id"), unit.get("unit_type"),
            layout.get("rooms"), layout.get("bathrooms"))


def comparable(unit, peer):
    if peer["id"] == unit["id"]:
        return False
    for field in ("minimum_lease_term_months", "furnishing_status"):
        if unit.get(field) in (None, "") or unit[field] != peer.get(field):
            return False
    area = positive_number(unit.get("area_sqm"))
    peer_area = positive_number(peer.get("area_sqm"))
    if area is None or peer_area is None:
        return False
    return min(area, peer_area) >= max(area, peer_area) * Decimal("0.8")


def shortlist(args):
    excluded = set(args.exclude)
    if args.db:
        excluded.update(tracked_units(args.db, args.account))
    units = {}
    params = {"status": "available", "per_page": 100}
    if args.community:
        params["community_id"] = args.community
    for page in range(1, args.pages + 1):
        payload = fetch("/api/units?" + urlencode(dict(params, page=page)))
        for unit in payload["data"]:
            if (unit.get("status") == "available" and price(unit)
                and (not args.community or (unit.get("community") or {}).get("id") == args.community)):
                units[unit["id"]] = unit
        last_page = payload["pagination"]["last_page"]
        if page >= last_page:
            break

    cohorts = defaultdict(list)
    for unit in units.values():
        if all(value is not None and value != "" for value in group(unit)):
            cohorts[group(unit)].append(unit)
    ranked = []
    for unit in units.values():
        if unit["id"] in excluded or not (unit.get("main_image") or {}).get("url"):
            continue
        city = (unit.get("community") or {}).get("city") or ""
        if args.city and args.city.casefold() not in city.casefold():
            continue
        move_in = available_date(unit)
        if args.move_in_by and (not move_in or move_in > args.move_in_by):
            continue
        rent = price(unit)
        if args.max_price and rent > args.max_price:
            continue
        peers = [price(peer) for peer in cohorts.get(group(unit), []) if comparable(unit, peer)]
        baseline = median(peers) if len(peers) >= 3 else None
        discount = (baseline - rent) / baseline if baseline else None
        savings = max(discount or 0, 0)
        ranked.append((-savings, rent, unit["id"], {
            **summarize(unit), "peer_count": len(peers),
            "peer_median_rm": str(baseline) if baseline else None,
            "below_peer_median_pct": round(float(discount * 100), 1) if discount is not None else None,
            "main_image": urljoin(PROD, unit["main_image"]["url"]),
        }))
    ranked.sort(key=lambda item: item[:3])
    candidates = [row[-1] for row in ranked[:args.limit]]
    if args.compact:
        internal_fields = ("id", "community", "layout", "unit_type", "area_sqm", "rent_price_monthly",
                           "furnishing_status", "available_date", "peer_count", "peer_median_rm")
        candidates = [{key: row[key] for key in internal_fields} for row in candidates]
    return {"pages_scanned": page, "last_page": last_page,
            "available_rows_scanned": len(units), "matching_candidates": len(ranked),
            "candidates": candidates}


def detail(args):
    unit_id = str(UUID(args.id))
    path = "/api/units/" + unit_id
    unit = fetch(path)["data"]
    if unit["id"] != unit_id or unit["status"] != "available" or not price(unit):
        raise ValueError("Production listing cannot be confirmed as available with a valid price")
    images = list(dict.fromkeys(urljoin(PROD, item["url"]) for item in (unit.get("images") or [])
                               if item.get("url")))
    return {**summarize(unit), "image_source": PROD, "images": images}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def photos(args):
    listing = detail(args)
    listing["downloaded"] = []
    listing["failed"] = []
    root = Path(args.output).expanduser().resolve()
    root.mkdir(mode=0o700, parents=True)
    opener = build_opener(NoRedirect)
    for index, url in enumerate(listing["images"], start=1):
        try:
            source = urlsplit(url)
            if (source.scheme != "https" or source.netloc not in PHOTO_HOSTS):
                raise ValueError("unrecognized original photo host")
            request = Request(url, headers={"Accept": "image/*"})
            with opener.open(request, timeout=25) as response:
                extension = PHOTO_FORMATS.get(response.headers.get_content_type())
                if not extension:
                    raise ValueError("unsupported photo MIME type")
                data = response.read(MAX_PHOTO_BYTES + 1)
                if not data or len(data) > MAX_PHOTO_BYTES:
                    raise ValueError("empty photo or original exceeds 30 MiB")
            path = root / f"{index:02d}{extension}"
            with path.open("xb") as out:
                out.write(data)
            listing["downloaded"].append({"url": url, "path": str(path)})
        except (OSError, ValueError) as error:
            listing["failed"].append({"url": url, "error": str(error)})
    return listing


def positive_int(value):
    parsed = int(value)
    if parsed < 1:
        raise argparse.ArgumentTypeError("must be positive")
    return parsed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    scan = commands.add_parser("shortlist")
    scan.add_argument("--pages", type=positive_int, default=3)
    scan.add_argument("--limit", type=positive_int, default=8)
    scan.add_argument("--community")
    scan.add_argument("--city")
    scan.add_argument("--move-in-by", type=date.fromisoformat)
    scan.add_argument("--exclude", action="append", default=[], metavar="UUID")
    scan.add_argument("--db", type=Path, help="persistent publish.sqlite3 used for deduplication")
    scan.add_argument("--account", help="stable account key in the publish log")
    scan.add_argument("--compact", action="store_true", help="return only fields needed for ranking")
    scan.add_argument("--max-price", type=Decimal)
    scan.set_defaults(run=shortlist)
    show = commands.add_parser("detail")
    show.add_argument("id")
    show.set_defaults(run=detail)
    download = commands.add_parser("photos", help="download the detail gallery into a new folder")
    download.add_argument("id")
    download.add_argument("--output", required=True)
    download.add_argument("--compact", action="store_true", help="omit source URLs from the downloaded gallery")
    download.set_defaults(run=photos)
    args = parser.parse_args()
    if args.command == "shortlist" and bool(args.db) != bool((args.account or "").strip()):
        parser.error("--db and --account must be used together")
    if args.command == "shortlist" and args.max_price is not None:
        if not args.max_price.is_finite() or args.max_price <= 0:
            parser.error("--max-price must be a positive finite number")
    try:
        result = args.run(args)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, sqlite3.Error) as error:
        parser.exit(1, f"StudyInMY API request failed ({type(error).__name__}): {error}\n")
    if args.command == "photos" and args.compact:
        result.pop("images")
        result.pop("image_source")
        result["downloaded"] = [item["path"] for item in result["downloaded"]]
    print(json.dumps(result, ensure_ascii=False, indent=None if getattr(args, "compact", False) else 2))


if __name__ == "__main__":
    main()
