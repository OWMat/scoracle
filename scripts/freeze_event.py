"""Freeze a finished event, so its files and website pages stay as they were.

    uv run python scripts/freeze_event.py darts-2026            # freeze (after the last build)
    uv run python scripts/freeze_event.py --check                # are all frozen events unchanged?
    uv run python scripts/freeze_event.py darts-2026 --update --reason "fixed a broken link"

Freezing does three things:

1. Stages the event's generated website pages (`website/<event>/`, normally not in git), so
   the pages are kept as they were last built instead of being regenerated from code that
   keeps changing.
2. Writes `events/<event>/frozen.json`: a fingerprint (SHA-256) of every file in
   `events/<event>/` and `website/<event>/`.
3. Installs a git pre-commit hook that runs `--check`, so a commit that changes a frozen file
   is refused. `uv run pytest` runs the same check.

`scripts/build_site.py` skips a frozen event's generator. The pages' content is frozen; the
site's shared look and menu keep following the rest of the site. The exact site as it was
published is in the git tag (`<event>-final`) and the gh-pages history.

A frozen event changes only on purpose: `--update --reason` refreshes the fingerprints and
records the date and the reason in frozen.json. Nothing here commits or tags.
"""

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from scoracle.core.config import PROJECT_ROOT

MANIFEST = "frozen.json"
HOOK = """#!/bin/sh
# Installed by scripts/freeze_event.py: refuse a commit that changes a frozen event.
uv run python scripts/freeze_event.py --check
"""


def manifest_path(event: str, root: Path = PROJECT_ROOT) -> Path:
    return root / "events" / event / MANIFEST


def is_frozen(event: str, root: Path = PROJECT_ROOT) -> bool:
    return manifest_path(event, root).exists()


def frozen_events(root: Path = PROJECT_ROOT) -> list[str]:
    return sorted(path.parent.name for path in (root / "events").glob(f"*/{MANIFEST}"))


def fingerprint(path: Path) -> str:
    """SHA-256 of the file, with Windows line endings read as Unix ones (git converts them)."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def event_files(event: str, root: Path = PROJECT_ROOT) -> list[str]:
    """Every file of the event that git tracks or would track: committed, staged or new."""
    listed = subprocess.run(
        [
            "git",
            "ls-files",
            "--cached",
            "--others",
            "--exclude-standard",
            "--",
            f"events/{event}",
            f"website/{event}",
        ],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    skip = f"events/{event}/{MANIFEST}"
    return sorted(
        name for name in set(listed.stdout.splitlines()) if name != skip and (root / name).is_file()
    )


def fingerprints(names: list[str], root: Path = PROJECT_ROOT) -> dict[str, str]:
    return {name: fingerprint(root / name) for name in names}


def differences(recorded: dict[str, str], current: dict[str, str]) -> list[str]:
    """What changed between the frozen fingerprints and the files as they are now."""
    problems = [
        f"changed: {name}"
        for name in sorted(recorded.keys() & current.keys())
        if recorded[name] != current[name]
    ]
    problems += [f"removed: {name}" for name in sorted(recorded.keys() - current.keys())]
    problems += [f"added:   {name}" for name in sorted(current.keys() - recorded.keys())]
    return problems


def check(event: str, root: Path = PROJECT_ROOT) -> list[str]:
    recorded = json.loads(manifest_path(event, root).read_text(encoding="utf-8"))["files"]
    return differences(recorded, fingerprints(event_files(event, root), root))


def now() -> str:
    return datetime.now(ZoneInfo("Europe/Amsterdam")).strftime("%Y-%m-%d %H:%M")


def freeze(event: str, update: bool, reason: str | None) -> None:
    if not (PROJECT_ROOT / "events" / event).is_dir():
        sys.exit(f"No event folder events/{event}/.")
    path = manifest_path(event)
    if path.exists() and not update:
        sys.exit(f'{event} is already frozen. Use --update --reason "..." to change it on purpose.')
    if update and not path.exists():
        sys.exit(f"{event} is not frozen yet: freeze it first, without --update.")
    if update and not reason:
        sys.exit("--update needs --reason: why a frozen event changes is part of its record.")

    site = PROJECT_ROOT / "website" / event
    if site.is_dir():  # the generated pages are ignored by git: stage them explicitly
        subprocess.run(
            ["git", "add", "--force", "--", f"website/{event}"], cwd=PROJECT_ROOT, check=True
        )
    names = event_files(event)
    if update:
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest.setdefault("updates", []).append({"on": now(), "reason": reason})
    else:
        manifest = {"event": event, "frozen_on": now(), "tag": f"{event}-final", "updates": []}
    manifest["files"] = fingerprints(names)
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    install_hook()
    print(
        f"{'Updated' if update else 'Froze'} {event}: {len(names)} files fingerprinted in "
        f"{path.relative_to(PROJECT_ROOT).as_posix()}."
    )
    print(
        "Next: uv run pytest, then commit"
        + ("." if update else f", then tag the commit: git tag {event}-final")
    )


def install_hook() -> None:
    hooks = PROJECT_ROOT / ".git" / "hooks"
    if not hooks.is_dir():
        return
    hook = hooks / "pre-commit"
    if hook.exists() and "freeze_event.py" not in hook.read_text(encoding="utf-8"):
        print(
            f"Note: {hook} exists already; add `uv run python scripts/freeze_event.py "
            "--check` to it by hand."
        )
        return
    hook.write_text(HOOK, encoding="utf-8", newline="\n")
    hook.chmod(0o755)


def check_all() -> int:
    problems = [f"{event}: {line}" for event in frozen_events() for line in check(event)]
    if problems:
        print("Frozen events changed (undo the change, or use --update --reason):")
        print("\n".join(f"  {line}" for line in problems))
        return 1
    print(f"Frozen events unchanged: {', '.join(frozen_events()) or 'none'}.")
    return 0


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("event", nargs="?", help="the event folder name, e.g. darts-2026")
    parser.add_argument("--check", action="store_true", help="check every frozen event")
    parser.add_argument("--update", action="store_true", help="refresh a frozen event on purpose")
    parser.add_argument("--reason", help="why a frozen event changes (with --update)")
    args = parser.parse_args()
    if args.check:
        sys.exit(check_all())
    if not args.event:
        parser.error("give an event, or --check")
    freeze(args.event, args.update, args.reason)


if __name__ == "__main__":
    main()
