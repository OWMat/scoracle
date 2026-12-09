"""Frozen events stay as they were (scripts/freeze_event.py)."""

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import freeze_event  # noqa: E402  (a script, imported to test it)


def test_no_frozen_event_has_changed() -> None:
    for event in freeze_event.frozen_events():
        assert freeze_event.check(event) == [], f"{event} is frozen but its files changed"


def test_fingerprint_ignores_windows_line_endings(tmp_path: Path) -> None:
    unix, windows = tmp_path / "unix.md", tmp_path / "windows.md"
    unix.write_bytes(b"line one\nline two\n")
    windows.write_bytes(b"line one\r\nline two\r\n")
    assert freeze_event.fingerprint(unix) == freeze_event.fingerprint(windows)


def test_differences_name_changed_removed_and_added_files() -> None:
    recorded = {"a.md": "1", "b.md": "2", "c.md": "3"}
    current = {"a.md": "1", "b.md": "changed", "d.md": "4"}
    assert freeze_event.differences(recorded, current) == [
        "changed: b.md",
        "removed: c.md",
        "added:   d.md",
    ]
    assert freeze_event.differences(recorded, dict(recorded)) == []


def test_frozen_events_are_found_by_their_manifest(tmp_path: Path) -> None:
    (tmp_path / "events" / "old-2026").mkdir(parents=True)
    (tmp_path / "events" / "new-2027").mkdir(parents=True)
    (tmp_path / "events" / "old-2026" / "frozen.json").write_text("{}", "utf-8")
    assert freeze_event.frozen_events(tmp_path) == ["old-2026"]
    assert freeze_event.is_frozen("old-2026", tmp_path)
    assert not freeze_event.is_frozen("new-2027", tmp_path)


def test_check_catches_edits_to_a_frozen_event_in_a_git_repository(tmp_path: Path) -> None:
    def git(*args: str) -> None:
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    git("init", "-q")
    (tmp_path / ".gitignore").write_text("website/*/_generated/\n", "utf-8")
    page = tmp_path / "website" / "old-2026" / "_generated" / "team.md"
    page.parent.mkdir(parents=True)
    page.write_text("my team\n", "utf-8")
    journal = tmp_path / "events" / "old-2026" / "journal.md"
    journal.parent.mkdir(parents=True)
    journal.write_text("| 1 | done |\n", "utf-8")
    git("add", ".")
    git("add", "--force", "website/old-2026")  # what freezing does with generated pages

    names = freeze_event.event_files("old-2026", tmp_path)
    assert names == ["events/old-2026/journal.md", "website/old-2026/_generated/team.md"]
    manifest = {"files": freeze_event.fingerprints(names, tmp_path)}
    freeze_event.manifest_path("old-2026", tmp_path).write_text(json.dumps(manifest), "utf-8")
    assert freeze_event.check("old-2026", tmp_path) == []

    page.write_text("another team\n", "utf-8")
    (journal.parent / "notes.md").write_text("new\n", "utf-8")
    journal.unlink()
    assert freeze_event.check("old-2026", tmp_path) == [
        "changed: website/old-2026/_generated/team.md",
        "removed: events/old-2026/journal.md",
        "added:   events/old-2026/notes.md",
    ]
