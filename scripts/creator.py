#!/usr/bin/env python3
"""Prepare a note and track the account holder's submission in the local creator center."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
from types import SimpleNamespace
from uuid import UUID

from publish_log import find_note, run as write_publish_log
from units import detail

SITES = {"xiaohongshu": "https://creator.xiaohongshu.com", "rednote": "https://creator.rednote.com"}


def load_draft(path, workdir, account, action):
    path = path.expanduser().resolve()
    draft = json.loads(path.read_text(encoding="utf-8"))
    unit = str(UUID(draft["unit_id"]))
    title = draft["title"].strip()
    body = draft["body"].strip()
    existing = find_note(workdir / "publish.sqlite3", account, unit)
    if action == "watch":
        if not existing or existing["status"] != "pending" or existing["title"] != title:
            raise ValueError("Watch requires a pending handoff with the same draft title")
        return {"unit_id": unit, "title": title, "body": body}
    if existing:
        raise ValueError("This unit is already tracked for this account. Check the publish log.")
    images = [(path.parent / image).resolve() for image in draft["images"]]
    topics = list(dict.fromkeys(tag.strip().lstrip("#") for tag in draft.get("topics", [])))
    if not title or not body or not images or len(images) > 18 or len(topics) > 10 or "" in topics:
        raise ValueError("Provide title, body, 1–18 images, and up to 10 nonempty topics")
    if any(not image.is_file() or image.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}
           for image in images):
        raise ValueError("Use existing JPG, PNG or WebP files for the preview")
    current = detail(SimpleNamespace(id=unit))
    for field in ("rent_price_monthly", "available_date", "minimum_lease_term_months"):
        if draft["checked_facts"][field] != current[field]:
            raise ValueError(f"{field} changed; refresh the draft first")
    return {"unit_id": unit, "title": title, "body": body, "images": [str(image) for image in images], "topics": topics}


def browser(args):
    npx = shutil.which("npx")
    if not npx:
        raise ValueError("Local Node.js/npm (npx) is required for Playwright")
    launcher = [npx]
    if Path(npx).suffix.lower() == ".cmd":
        node = shutil.which("node")
        runner = Path(npx).parent / "node_modules" / "npm" / "bin" / "npx-cli.js"
        if not node or not runner.is_file():
            raise ValueError("Install the standard Node.js distribution with npm on this computer")
        launcher = [node, str(runner)]
    key = sha256(f"{args.site}:{args.account}".encode()).hexdigest()[:12]
    workdir = args.workdir.expanduser().resolve()
    workdir.mkdir(mode=0o700, parents=True, exist_ok=True)
    site = SITES[args.site]
    cli = [*launcher, "--yes", "--package", "@playwright/cli@0.1.25",
           "playwright-cli", f"--session=studyin-{key}", "--raw"]

    def call(*command):
        result = subprocess.run([*cli, *command], cwd=workdir, encoding="utf-8", capture_output=True, timeout=150)
        return result.returncode, result.stdout.strip(), result.stderr.strip()

    if args.command in ("prepare", "handoff", "watch"):
        draft = load_draft(args.draft, workdir, args.account, args.command)
    else:
        draft = {"title": getattr(args, "title", "").strip()}
    code, tabs, error = call("tab-list")
    if "is not open" in tabs and args.command in ("handoff", "watch"):
        return {"state": "editor_not_open"}
    if args.command == "open" or "is not open" in tabs:
        if tabs.startswith("- ") and not code:
            return {"state": "browser_open"}
        code, output, error = call("open", site + "/new/note-manager", "--headed", "--browser=chrome",
                                   "--persistent", "--profile=" + str(workdir / f"browser-{key}"))
        if code or output.startswith("### Error"):
            raise ValueError(error or output or "Could not open Playwright Chrome")
        if args.command == "open":
            return {"state": "browser_open"}
    elif code or not tabs.startswith("- "):
        raise ValueError(error or tabs or "Could not connect to Playwright")

    flow = Path(__file__).with_name("creator_flow.js").read_text(encoding="utf-8").strip()
    payload = json.dumps({"site": site, "nickname": args.nickname, "action": args.command, "draft": draft})
    with tempfile.TemporaryDirectory() as folder:
        script = Path(folder) / "flow.js"
        script.write_text(f"async page => ({flow})(page, {payload})", encoding="utf-8")
        code, output, error = call("run-code", "--filename=" + str(script))
    if code or output.startswith("### Error"):
        raise ValueError(error or output.removeprefix("### Error").strip() or "Playwright did not complete the operation")
    result = json.loads(output)
    state = result["state"]
    if ((args.command == "handoff" and state == "ready_for_review")
            or (args.command == "watch" and state in ("submitted", "scheduled"))):
        params = SimpleNamespace(
            account=args.account, unit_id=draft["unit_id"], title=draft["title"],
            command="handoff" if args.command == "handoff" else "record",
            status=state, note_reference=None,
        )
        with sqlite3.connect(workdir / "publish.sqlite3") as db:
            db.row_factory = sqlite3.Row
            result["record"] = write_publish_log(db, params)["status"]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True, type=Path)
    parser.add_argument("--account", required=True)
    parser.add_argument("--site", choices=SITES, default="xiaohongshu")
    parser.add_argument("--nickname", help="exact account display name in creator center")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("open")
    commands.add_parser("prepare").add_argument("draft", type=Path)
    commands.add_parser("handoff", help="recheck the open editor and register the unit").add_argument("draft", type=Path)
    commands.add_parser("watch", help="wait for the account holder's submission receipt").add_argument("draft", type=Path)
    commands.add_parser("verify").add_argument("title")
    args = parser.parse_args()
    args.account = args.account.strip()
    args.nickname = (args.nickname or "").strip()
    if not args.account or (args.command != "open" and not args.nickname):
        parser.error("provide an account key and, for prepare or verify, the exact account nickname")
    if args.command == "verify" and not args.title.strip():
        parser.error("verify requires the exact note title")
    try:
        result = browser(args)
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, subprocess.SubprocessError) as error:
        parser.exit(1, f"Creator workflow: {str(error).splitlines()[0]}\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
