"""Experiment 002: K per level, starting values, provisional K, uncertainty shrink, and
fitting the Elo-to-leg conversion on match results instead of leg scores.

Settings were compared on the tuning period (1 Jul 2025 - 30 Apr 2026). The chosen
combination was then checked once on the holdout (1 May - 2 Nov 2026).

    uv run python events/darts-2026/experiments/002-elo-settings/run.py
"""

import sys
from dataclasses import dataclass, replace
from datetime import date

from scoracle.core.db import connect
from scoracle.sports.darts.backtest import load_matches
from scoracle.sports.darts.elo import EloConfig, Match
from scoracle.sports.darts.walkforward import walk_forward

TUNE = {"test_from": date(2025, 7, 1), "test_to": date(2026, 4, 30)}
HOLDOUT = {"test_from": date(2026, 5, 1), "test_to": None}

# The settings before this experiment, spelled out so the run stays reproducible even
# though the defaults have since changed.
BASE = EloConfig(
    k_major=32,
    k_tour=24,
    k_minor=24,
    provisional_matches=0,
    inactivity_grace_days=None,
    seed_until=None,
    mov_weight=0,
    elite_rating=None,
)
CHOSEN = replace(BASE, k_minor=8, provisional_matches=20, provisional_multiplier=2)


@dataclass(frozen=True)
class Variant:
    config: EloConfig
    shrink: float = 0.0
    fit_to: str = "scores"


ONE_AT_A_TIME = {
    "baseline (K 32/24/24)": Variant(BASE),
    "minor K 12": Variant(replace(BASE, k_minor=12)),
    "minor K 8": Variant(replace(BASE, k_minor=8)),
    "start minor 1400": Variant(replace(BASE, start_minor=1400)),
    "start minor 1300": Variant(replace(BASE, start_minor=1300)),
    "provisional 20 x2": Variant(replace(BASE, provisional_matches=20, provisional_multiplier=2)),
    "shrink c=10": Variant(BASE, shrink=10),
    "shrink c=25": Variant(BASE, shrink=25),
    "shrink c=50": Variant(BASE, shrink=50),
}
COMBINATIONS = {
    "baseline, fit on results": Variant(BASE, fit_to="outcomes"),
    "chosen, fit on scores": Variant(CHOSEN),
    "chosen, fit on results": Variant(CHOSEN, fit_to="outcomes"),
}
HOLDOUT_CHECK = {
    "baseline": Variant(BASE),
    "chosen, fit on results": Variant(CHOSEN, fit_to="outcomes"),
}


def row(name: str, matches: list[Match], variant: Variant, window: dict) -> str:
    result = walk_forward(
        matches, variant.config, uncertainty_matches=variant.shrink, fit_to=variant.fit_to, **window
    )
    scores = result.scores()

    def ll(group: str) -> str:
        return f"{scores[group]['Elo + format'].log_loss:.3f}" if group in scores else "-"

    return (
        f"{name:<28}{scores['All']['Elo + format'].log_loss:>8.4f}{ll('Majors'):>9}"
        f"{ll('World Championship'):>8}{scores['All']['plain Elo'].log_loss:>10.4f}"
        f"   n={scores['All']['coin flip'].n}"
    )


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    con = connect()
    matches = load_matches(con)
    con.close()
    header = f"{'variant':<28}{'All':>8}{'Majors':>9}{'WC':>8}{'plainElo':>10}"
    for title, variants, window in [
        ("TUNING: one change at a time", ONE_AT_A_TIME, TUNE),
        ("TUNING: combinations", COMBINATIONS, TUNE),
        ("HOLDOUT: final check", HOLDOUT_CHECK, HOLDOUT),
    ]:
        print(f"\n{title} (log loss, Elo + format)\n{header}")
        for name, variant in variants.items():
            print(row(name, matches, variant, window))


if __name__ == "__main__":
    main()
