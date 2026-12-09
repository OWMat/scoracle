"""Experiment 015, check on the real draw: does the margin method change the team or the
round 1 captain?

Runs the forecast twice on the current inputs (draw, categories, points table, odds.csv),
once with Shin's method (what the pipeline uses) and once with normalisation, with the
same random numbers, and prints both teams and round 1 captain rankings. Writes no files.

    uv run python events/darts-2026/experiments/015-margin-removal/real_draw.py
"""

import contextlib
import io
import re
import sys

from scoracle.core.config import PROJECT_ROOT
from scoracle.sports.darts import state
from scoracle.sports.darts.odds import implied_probability, normalised_probability

sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "darts"))
import darts_forecast  # noqa: E402  (the forecast script, reused as a module)

ARGS = ["--seed", "2026", "--no-write"]


class Captured(io.StringIO):
    """Collects the printed report; the forecast script reconfigures stdout, so accept it."""

    def reconfigure(self, **_: object) -> None:
        pass


def forecast_report(conversion) -> str:
    """The forecast report (as printed by --no-write) with the given odds conversion."""
    state.implied_probability = conversion
    sys.argv = ["darts_forecast.py", *ARGS]
    out = Captured()
    with contextlib.redirect_stdout(out):
        darts_forecast.main()
    return out.getvalue()


def section(report: str, heading: str) -> str:
    match = re.search(rf"^## {heading}.*?(?=^## )", report, re.MULTILINE | re.DOTALL)
    return match[0].strip() if match else f"(no section '{heading}')"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    reports = {
        "Shin": forecast_report(implied_probability),
        "normalisation": forecast_report(normalised_probability),
    }
    for method, report in reports.items():
        print(f"\n######## {method}\n")
        print(section(report, "Scorito team"))
        print()
        print(section(report, "Captain"))


if __name__ == "__main__":
    main()
