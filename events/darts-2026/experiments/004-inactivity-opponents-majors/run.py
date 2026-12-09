"""Experiment 004: inactivity decay, opponent experience (Glicko-style), higher major K.

Main metric: log loss on majors + World Championship. Settings compared on the tuning
period, the chosen combination checked once on the holdout.

    uv run python events/darts-2026/experiments/004-inactivity-opponents-majors/run.py
"""

import sys
from dataclasses import replace
from datetime import date

from scoracle.core.db import connect
from scoracle.sports.darts.backtest import load_matches
from scoracle.sports.darts.elo import EloConfig, Match
from scoracle.sports.darts.walkforward import MAIN_METRIC, RETURNING, walk_forward

TUNE = {"test_from": date(2025, 7, 1), "test_to": date(2026, 4, 30)}
HOLDOUT = {"test_from": date(2026, 5, 1), "test_to": None}

# Settings after experiments 002-003, pinned so this run stays reproducible.
BASE = EloConfig(
    k_major=32, inactivity_grace_days=None, seed_until=None, mov_weight=0, elite_rating=None
)


def inactive(half_life_days: float) -> EloConfig:
    return replace(BASE, inactivity_grace_days=60, inactivity_half_life_days=half_life_days)


CHOSEN = replace(inactive(180), k_major=48)

VARIANTS = {
    "baseline": BASE,
    "inactivity: grace 60d, half-life 730d": inactive(730),
    "inactivity: grace 60d, half-life 365d": inactive(365),
    "inactivity: grace 60d, half-life 180d": inactive(180),
    "inactivity: grace 60d, half-life 90d": inactive(90),
    "opponent experience N=10": replace(BASE, opponent_experience_matches=10),
    "opponent experience N=20": replace(BASE, opponent_experience_matches=20),
    "opponent experience N=40": replace(BASE, opponent_experience_matches=40),
    "major K 40": replace(BASE, k_major=40),
    "major K 48": replace(BASE, k_major=48),
    "major K 64": replace(BASE, k_major=64),
    "chosen: inactivity 180d + major K 48": CHOSEN,
}


def line(name: str, matches: list[Match], config: EloConfig, window: dict) -> str:
    scores = walk_forward(matches, config, **window).scores()

    def ll(group: str, digits: int = 3) -> str:
        if group not in scores:
            return "-"
        return f"{scores[group]['Elo + format'].log_loss:.{digits}f}"

    n_returning = scores[RETURNING]["coin flip"].n if RETURNING in scores else 0
    return (
        f"{name:<40}{ll(MAIN_METRIC, 4):>9}{ll('All', 4):>9}{ll('World Championship'):>8}"
        f"{ll(RETURNING):>11} (n={n_returning})"
    )


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    con = connect()
    matches = load_matches(con)
    con.close()
    header = f"{'variant':<40}{'Maj+WC':>9}{'All':>9}{'WC':>8}{'Returning':>11}"
    print("TUNING (Jul 2025 - Apr 2026), log loss\n" + header)
    for name, config in VARIANTS.items():
        print(line(name, matches, config, TUNE))
    print("\nHOLDOUT (May - Nov 2026)\n" + header)
    print(line("baseline", matches, BASE, HOLDOUT))
    print(line("chosen", matches, CHOSEN, HOLDOUT))


if __name__ == "__main__":
    main()
