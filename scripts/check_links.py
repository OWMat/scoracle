"""Find broken relative links in the project's Markdown files and website pages (.qmd).

    uv run python scripts/check_links.py

Checks every [text](path) link that points to a local file or folder. Web links and
in-page anchors are skipped.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Generated folders are skipped: the website fragments in _generated/ hold links relative to
# the page that includes them, and site/ is the built website.
SKIP_DIRS = {
    ".venv",
    ".git",
    ".pytest_cache",
    ".ruff_cache",
    "data",
    "_generated",
    "site",
    ".quarto",
}
# Website pages written by scripts/build_site.py on every build (not in git), such as one page
# per experiment. Links into them are not checked here: they may not exist before a build.
# The built site's own link check covers them.
GENERATED_PAGES = ("website/*/method/experiments/*",)
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")


def is_generated(path: Path, root: Path = ROOT) -> bool:
    try:
        relative = path.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return any(relative.match(pattern) for pattern in GENERATED_PAGES)


def broken_links(root: Path = ROOT) -> list[tuple[Path, str]]:
    problems = []
    for md in [*root.rglob("*.md"), *root.rglob("*.qmd")]:
        if SKIP_DIRS & set(md.relative_to(root).parts) or is_generated(md, root):
            continue
        for target in LINK.findall(md.read_text(encoding="utf-8")):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            path = target.split("#", 1)[0]
            if path and is_generated(md.parent / path, root):
                continue
            if path and not (md.parent / path).exists():
                problems.append((md.relative_to(root), target))
    return problems


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    problems = broken_links()
    for md, target in problems:
        print(f"{md}: {target}")
    print(f"{len(problems)} broken link(s)")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
