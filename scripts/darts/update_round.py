"""The routine between rounds, in one command.

    uv run python scripts/darts/update_round.py            # results, odds, forecast, website
    uv run python scripts/darts/update_round.py --quick    # a fast forecast (half a minute)
    uv run python scripts/darts/update_round.py --commit   # ... and commit the new files

Runs, in this order:

1. scripts/darts/fetch_darts_results.py   new results from Wikipedia
2. scripts/darts/fetch_darts_odds.py      bookmaker odds for the open matches
3. scripts/darts/darts_forecast.py        the forecast, the team and the captain advice
4. scripts/build_site.py            the website preview

Steps 1 and 2 depend on other websites. If one fails, the script says so and goes on: the
forecast then uses what is already there, and missing results can be typed with
scripts/darts/darts_result.py before running this again.
"""

import argparse
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from event import REPORTS, TOURNAMENT

from scoracle.core.config import PROJECT_ROOT

SCRIPTS = Path(__file__).parent  # scripts/darts/
SHARED_SCRIPTS = SCRIPTS.parent  # scripts/: the website build is shared by all events
# What a forecast run changes; only these folders are committed by --commit.
COMMIT_PATHS = [TOURNAMENT, REPORTS]


def run_step(title: str, script: str, *arguments: str) -> bool:
    """Run one of the scripts; True if it finished without an error."""
    print(f"\n=== {title} ===", flush=True)
    path = SCRIPTS / script if (SCRIPTS / script).exists() else SHARED_SCRIPTS / script
    result = subprocess.run([sys.executable, str(path), *arguments], check=False)
    return result.returncode == 0


def commit(now: datetime) -> None:
    """Commit the tournament files and the reports. Pushing stays a separate, manual step."""
    paths = [str(path) for path in COMMIT_PATHS]
    subprocess.run(["git", "add", "--", *paths], cwd=PROJECT_ROOT, check=True)
    staged = subprocess.run(
        ["git", "diff", "--cached", "--name-only"],
        cwd=PROJECT_ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()
    if not staged:
        print("Nothing new to commit.")
        return
    message = f"Forecast update {now:%Y-%m-%d %H:%M}"
    subprocess.run(["git", "commit", "--quiet", "-m", message, "--", *paths], cwd=PROJECT_ROOT)
    print(f'Committed {len(staged)} files as "{message}". To upload: git push')


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--quick", action="store_true", help="fixed ratings, 10,000 simulations")
    parser.add_argument("--no-results", action="store_true", help="skip Wikipedia")
    parser.add_argument("--no-odds", action="store_true", help="skip the odds (saves requests)")
    parser.add_argument("--commit", action="store_true", help="commit tournament files and reports")
    args = parser.parse_args()
    now = datetime.now().astimezone()

    notes = []
    if not args.no_results and not run_step("Results (Wikipedia)", "fetch_darts_results.py"):
        notes.append(
            "Results were not updated. Check with `darts_result.py --list`, type what is "
            'missing (`darts_result.py "Littler 3-1 White"`) and run this again.'
        )
    if not args.no_odds and not run_step("Odds (OddsPapi)", "fetch_darts_odds.py"):
        notes.append("Odds were not updated: the forecast uses the odds already in odds.csv.")

    forecast_options = ["--fixed-ratings", "--simulations", "10000"] if args.quick else []
    if not run_step("Forecast", "darts_forecast.py", *forecast_options):
        sys.exit("\nThe forecast failed, so nothing else was done. The message above says why.")
    if not run_step("Website", "build_site.py"):
        notes.append("The website preview was not rebuilt.")

    print("\n=== Done ===")
    for note in notes:
        print(f"! {note}")
    print(f"Report:  {REPORTS / 'wc-forecast.md'}  (captain advice is in there)")
    print(f"Website: {PROJECT_ROOT / 'site' / 'index.html'}")
    if args.commit:
        commit(now)
    else:
        print("Not committed. Run again with --commit, or commit by hand.")


if __name__ == "__main__":
    main()
