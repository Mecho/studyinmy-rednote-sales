#!/usr/bin/env python3
"""Track human handoffs and verified Rednote note status per account and unit."""
import argparse
import json
from pathlib import Path
import sqlite3
from uuid import UUID


def ensure_notes(db):
    db.execute("""
        CREATE TABLE IF NOT EXISTS notes (
            account TEXT NOT NULL,
            unit_id TEXT NOT NULL,
            title TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            handed_off_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            note_reference TEXT,
            PRIMARY KEY (account, unit_id)
        )
    """)


def tracked_units(path, account):
    if not path.expanduser().exists():
        return set()
    with sqlite3.connect(path.expanduser()) as db:
        ensure_notes(db)
        return {row[0] for row in db.execute("SELECT unit_id FROM notes WHERE account = ?", (account.strip(),))}


def find_note(path, account, unit_id):
    if not path.exists():
        return None
    with sqlite3.connect(path) as db:
        db.row_factory = sqlite3.Row
        ensure_notes(db)
        return db.execute("SELECT * FROM notes WHERE account = ? AND unit_id = ?", (account, unit_id)).fetchone()


def run(db, args):
    ensure_notes(db)
    if args.command == "list":
        return [dict(row) for row in db.execute(
            "SELECT * FROM notes WHERE account = ? ORDER BY handed_off_at DESC",
            (args.account,),
        )]

    key = (args.account, str(args.unit_id))
    if args.command == "handoff":
        try:
            db.execute("INSERT INTO notes (account, unit_id, title) VALUES (?, ?, ?)",
                       (*key, args.title))
        except sqlite3.IntegrityError as error:
            raise ValueError("Existing handoff for this account and unit. Check the creator center.") from error
    elif args.command == "import-published":
        db.execute("""
            INSERT INTO notes (account, unit_id, title, status, note_reference)
            VALUES (?, ?, ?, 'published', ?)
            ON CONFLICT (account, unit_id) DO UPDATE SET status = 'published',
                title = excluded.title, note_reference = excluded.note_reference,
                updated_at = CURRENT_TIMESTAMP
        """, (*key, args.title, args.note_reference))
    elif args.command == "record":
        changed = db.execute("""
            UPDATE notes SET status = ?, note_reference = COALESCE(?, note_reference),
                updated_at = CURRENT_TIMESTAMP
            WHERE account = ? AND unit_id = ? AND status IN ('pending', 'submitted', 'scheduled', 'reviewing', ?)
        """, (args.status, args.note_reference, *key, args.status))
        if not changed.rowcount:
            raise ValueError("Missing handoff or invalid status change. Check the creator center.")
    else:
        removed = db.execute(
            "DELETE FROM notes WHERE account = ? AND unit_id = ? AND status = 'pending'", key
        )
        if not removed.rowcount:
            raise ValueError("Only a pending handoff can be cleared.")
        return {"status": "cleared", "unit_id": key[1]}
    row = db.execute("SELECT * FROM notes WHERE account = ? AND unit_id = ?", key).fetchone()
    return dict(row)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--account", required=True, help="stable Rednote ID or unique configured key")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    handoff = commands.add_parser("handoff")
    handoff.add_argument("unit_id", type=UUID)
    handoff.add_argument("--title", required=True)
    existing = commands.add_parser("import-published", help="register an already published note after checking its unit")
    existing.add_argument("unit_id", type=UUID)
    existing.add_argument("--title", required=True, help="exact published title")
    existing.add_argument("--note-reference", required=True, help="verified note URL or ID")
    record = commands.add_parser("record")
    record.add_argument("unit_id", type=UUID)
    record.add_argument("status", choices=("submitted", "reviewing", "published", "rejected", "scheduled"))
    record.add_argument("--note-reference", help="verified note URL or ID")
    clear = commands.add_parser("clear-unsubmitted")
    clear.add_argument("unit_id", type=UUID)
    args = parser.parse_args()
    args.account = args.account.strip()
    title = getattr(args, "title", None)
    if not args.account or (title is not None and not title.strip()):
        parser.error("account and title must be nonempty")
    if args.command == "import-published" and not args.note_reference.strip():
        parser.error("import-published requires the verified note URL or ID")
    path = args.db.expanduser()
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with sqlite3.connect(path) as db:
            db.row_factory = sqlite3.Row
            result = run(db, args)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, sqlite3.Error, ValueError) as error:
        parser.exit(1, f"Rednote publish log: {error}\n")


if __name__ == "__main__":
    main()
