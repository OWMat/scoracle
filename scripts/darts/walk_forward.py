"""Walk-forward evaluation of the darts Elo model on all tour-level matches.

uv run python scripts/darts/walk_forward.py
"""

import sys

from scoracle.core.db import connect
from scoracle.sports.darts.backtest import load_matches
from scoracle.sports.darts.walkforward import (
    VALIDATION_TEST_TO,
    WalkForwardResult,
    walk_forward,
)


def print_report(result: WalkForwardResult) -> None:
    print(
        f"Conversion fitted on {result.n_scale_matches} earlier matches: scale {result.scale:.0f}"
    )
    print(f"\n{'group':<22}{'n':>6}{'coin':>8}{'plain Elo':>11}{'Elo+format':>12}{'fav. won':>10}")
    for group, models in sorted(result.scores().items(), key=lambda kv: -kv[1]["coin flip"].n):
        n = models["coin flip"].n
        print(
            f"{group:<22}{n:>6}{models['coin flip'].log_loss:>8.3f}"
            f"{models['plain Elo'].log_loss:>11.3f}{models['Elo + format'].log_loss:>12.3f}"
            f"{models['Elo + format'].accuracy:>10.1%}"
        )
    print(f"\n(log loss, lower is better; test window 1 Jul 2025 to {VALIDATION_TEST_TO})")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    con = connect()
    matches = load_matches(con)
    con.close()
    print_report(walk_forward(matches, test_to=VALIDATION_TEST_TO))


if __name__ == "__main__":
    main()
