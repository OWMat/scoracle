"""Experiment 003: how much memory should Elo have, does older history help, and should
World Championship matches count extra?

    uv run python events/darts-2026/experiments/003-recency-history-wc-weight/run.py
"""

import sys
from dataclasses import replace
from datetime import date

from scoracle.core.db import connect
from scoracle.sports.darts.backtest import load_matches
from scoracle.sports.darts.elo import EloConfig, Match
from scoracle.sports.darts.walkforward import walk_forward

TUNE = {"test_from": date(2025, 7, 1), "test_to": date(2026, 4, 30)}
HOLDOUT = {"test_from": date(2026, 5, 1), "test_to": None}
# Settings after experiment 002, pinned so this run stays reproducible.
BASE = EloConfig(
    k_major=32, inactivity_grace_days=None, seed_until=None, mov_weight=0, elite_rating=None
)


def scaled(factor: float) -> EloConfig:
    """All K values times `factor`: higher = shorter memory, lower = longer memory."""
    return replace(
        BASE,
        k_major=BASE.k_major * factor,
        k_tour=BASE.k_tour * factor,
        k_minor=BASE.k_minor * factor,
    )


def line(name: str, matches: list[Match], config: EloConfig, window: dict, **kwargs) -> str:
    scores = walk_forward(matches, config, **window, **kwargs).scores()

    def ll(group: str) -> str:
        return f"{scores[group]['Elo + format'].log_loss:.3f}" if group in scores else "-"

    return (
        f"{name:<34}{scores['All']['Elo + format'].log_loss:>8.4f}{ll('Players Championship'):>8}"
        f"{ll('European Tour'):>8}{ll('Majors'):>8}{ll('World Championship'):>8}"
    )


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    con = connect()
    matches = load_matches(con)
    con.close()
    header = f"{'variant':<34}{'All':>8}{'PC':>8}{'ET':>8}{'Majors':>8}{'WC':>8}"

    print("A. MEMORY LENGTH: all K values scaled (tuning period)\n" + header)
    for factor in (0.5, 0.75, 1.0, 1.25, 1.5):
        print(line(f"K x {factor}", matches, scaled(factor), TUNE))

    print("\nB. WORLD CHAMPIONSHIP WEIGHT (tuning period; only 2 editions in the data)\n" + header)
    for k in (None, 48, 64):
        print(
            line(
                f"K World Championship = {k or 'major (32)'}",
                matches,
                replace(BASE, k_world_championship=k),
                TUNE,
            )
        )

    print("\nC. DOES OLDER HISTORY HELP? Holdout May-Nov 2026, same settings\n" + header)
    for start in (date(2024, 11, 1), date(2025, 5, 1), date(2025, 11, 1)):
        subset = [m for m in matches if m.played_on >= start]
        # fit the conversion on the 6 months before the holdout in every case
        print(
            line(
                f"history from {start}",
                subset,
                BASE,
                HOLDOUT,
                scale_fit_from=date(2025, 11, 1),
            )
        )


if __name__ == "__main__":
    main()
