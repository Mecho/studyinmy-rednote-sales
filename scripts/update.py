#!/usr/bin/env python3
"""Update a Git-installed copy of the skill without merging local changes."""
import json
import os
from pathlib import Path
import subprocess


def update(root):
    if not (root / ".git").exists():
        return "manual_install"

    def git(*args):
        return subprocess.run(
            ["git", "-C", str(root), *args], capture_output=True, text=True, timeout=15,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        )

    try:
        status = git("status", "--porcelain", "--untracked-files=no")
        if status.returncode:
            return "using_local_version"
        if status.stdout.strip():
            return "local_changes"
        before = git("rev-parse", "HEAD")
        if before.returncode or git("pull", "--ff-only").returncode:
            return "using_local_version"
        after = git("rev-parse", "HEAD")
        if after.returncode:
            return "using_local_version"
        return "updated" if before.stdout != after.stdout else "up_to_date"
    except (OSError, subprocess.TimeoutExpired):
        return "using_local_version"


if __name__ == "__main__":
    print(json.dumps({"state": update(Path(__file__).resolve().parent.parent)}))
