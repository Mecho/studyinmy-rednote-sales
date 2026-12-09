#!/usr/bin/env python3
"""Install the complete skill into the selected tool's user skill directory."""
import argparse
from pathlib import Path
import shutil


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tool", choices=("codex", "claude-code", "custom"))
    parser.add_argument("--skills-dir", type=Path)
    args = parser.parse_args()
    if args.tool == "custom" and args.skills_dir is None:
        parser.error("custom requires --skills-dir")
    defaults = {"codex": ".agents/skills", "claude-code": ".claude/skills"}
    root = args.skills_dir or Path.home() / defaults[args.tool]
    target = root.expanduser() / "studyinmy-rednote-sales"
    source = Path(__file__).resolve().parent
    try:
        shutil.copytree(source, target, ignore=shutil.ignore_patterns(".git", "__pycache__", ".DS_Store"))
    except FileExistsError:
        parser.exit(1, f"Skill already exists: {target}. Move the old copy out of the skills directory before updating.\n")
    except OSError as error:
        parser.exit(1, f"Installation failed: {error}\n")
    print(target / "SKILL.md")


if __name__ == "__main__":
    main()
