"""Build a local preview of the public website (Quarto).

    uv run python scripts/build_site.py           # generate the data fragments and build site/
    uv run python scripts/build_site.py --open    # ... and show it in the browser (Ctrl+C stops)
    uv run python scripts/build_site.py --serve   # live preview that reloads on every change

Two steps:

1. Every event with data pages writes its fragments (tables, heatmap, bracket, figures) into
   website/<event>/_generated/, from the event's report files. Those files are not in git:
   they are rebuilt on every run. One generator per event, listed in EVENTS. A frozen
   event (scripts/freeze_event.py) is skipped: its pages are committed and stay as they were.
2. Quarto turns website/ into the finished site (website/_site/), which is copied to site/.

Nothing here publishes anything: it only writes files on this computer.
"""

import argparse
import shutil
import subprocess
import sys
import webbrowser
from collections.abc import Callable
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from scoracle.core.config import PROJECT_ROOT

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS / "darts"))
import site_pages as darts_pages  # noqa: E402  (scripts/darts/site_pages.py)
from freeze_event import is_frozen  # noqa: E402  (scripts/freeze_event.py)

WEBSITE = PROJECT_ROOT / "website"
SITE = PROJECT_ROOT / "site"
# Event folder on the site -> (default reports folder, generator writing its fragments).
EVENTS: dict[str, tuple[Path, Callable[[Path, Path], int]]] = {
    darts_pages.SITE_FOLDER.name: (darts_pages.REPORTS, darts_pages.generate),
}
# Where the Windows installer puts Quarto, for a shell that started before it was installed.
QUARTO_FALLBACK = Path("C:/Program Files/Quarto/bin/quarto.exe")
# A fixed port, so the browser remembers the light/dark choice between previews (it stores
# it per address).
PREVIEW_PORT = 8765


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        pass  # no line per file served


def show(folder: Path) -> None:
    """Serve the built site on this computer only and open it in the browser.

    Opening index.html as a file is not enough: for file pages Quarto does not remember the
    light/dark choice from one page to the next, and search does not work.
    """
    handler = partial(QuietHandler, directory=str(folder))
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PREVIEW_PORT), handler)
    except OSError:  # port in use (another preview?): take any free one
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    url = f"http://127.0.0.1:{server.server_port}/"
    print(f"Showing the site at {url} (this computer only). Press Ctrl+C to stop.")
    webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def quarto() -> str:
    found = shutil.which("quarto")
    if found:
        return found
    if QUARTO_FALLBACK.exists():
        return str(QUARTO_FALLBACK)
    sys.exit("Quarto is not installed: see https://quarto.org/docs/get-started/.")


def generate(reports: Path | None) -> int:
    """Write every event's fragments. `reports` overrides the reports folder (one event)."""
    count = 0
    for folder, (default_reports, write) in EVENTS.items():
        if is_frozen(folder):
            print(f"{folder} is frozen: its pages are kept as committed.")
            continue
        count += write(reports or default_reports, WEBSITE / folder)
    return count


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--reports", type=Path, help="another reports folder (testing)")
    parser.add_argument("--out", type=Path, default=SITE)
    parser.add_argument("--open", action="store_true", help="show the built site in the browser")
    parser.add_argument("--serve", action="store_true", help="live preview instead of a build")
    args = parser.parse_args()

    count = generate(args.reports)
    print(f"Generated {count} fragments under {WEBSITE}.")
    if args.serve:
        subprocess.run([quarto(), "preview", str(WEBSITE)], check=True)
        return
    # Quarto builds inside the project (website/_site/); the finished site is copied to `out`.
    subprocess.run([quarto(), "render", str(WEBSITE), "--quiet"], check=True)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    for old in out.iterdir():  # empty it, but keep the folder (a preview server may use it)
        shutil.rmtree(old) if old.is_dir() else old.unlink()
    shutil.copytree(WEBSITE / "_site", out, dirs_exist_ok=True)
    print(f"Built the site in {out}. Run with --open to see it in the browser.")
    if args.open:
        show(out)


if __name__ == "__main__":
    main()
