"""Experiment 009: a lower K for top-rated players (as FIDE does in chess).

Prompted by Littler dropping below Humphries after four losses in six weeks.

    uv run python events/darts-2026/experiments/009-elite-k/run.py
"""

import sys
from dataclasses import replace
from datetime import date
from math import log

from scoracle.core.db import connect
from scoracle.sports.darts.backtest import load_matches
from scoracle.sports.darts.elo import EloConfig, Match, run_elo
from scoracle.sports.darts.walkforward import (
    MAIN_METRIC,
    quarterly_folds,
    rolling_origin,
    walk_forward,
)

V1_2 = EloConfig(elite_rating=None)  # model v1.2 (git tag darts-elo-v1.2)
VARIANTS = {
    "v1.2": V1_2,
    "elite >= 2100, K x 0.75": replace(V1_2, elite_rating=2100, elite_k_multiplier=0.75),
    "elite >= 2100, K x 0.5": replace(V1_2, elite_rating=2100, elite_k_multiplier=0.5),
    "elite >= 2000, K x 0.75": replace(V1_2, elite_rating=2000, elite_k_multiplier=0.75),
    "elite >= 2000, K x 0.5": replace(V1_2, elite_rating=2000, elite_k_multiplier=0.5),
}
TODAY = date(2026, 11, 9)


def match_key(m: Match) -> tuple:
    return (m.played_on, m.winner, m.loser, m.round)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    con = connect()
    matches = load_matches(con)
    names = dict(
        con.execute(
            "SELECT winner_id, winner_name FROM darts_results "
            "UNION SELECT loser_id, loser_name FROM darts_results"
        ).fetchall()
    )
    con.close()
    littler = next(p for p, n in names.items() if n == "Luke Littler")
    humphries = next(p for p, n in names.items() if n == "Luke Humphries")

    # Fixed "elite" subset: test matches where a top-5% player (by v1.2 rating) took part
    base = walk_forward(matches, V1_2)
    top = sorted(max(p.rated.winner_rating, p.rated.loser_rating) for p in base.predictions)
    cutoff = top[int(len(top) * 0.95)]
    elite_keys = {
        match_key(p.rated.match)
        for p in base.predictions
        if max(p.rated.winner_rating, p.rated.loser_rating) >= cutoff
    }

    def ll(scores: dict, group: str) -> float:
        return scores[group]["Elo + format"].log_loss

    folds = quarterly_folds()
    baseline = rolling_origin(matches, folds, V1_2)
    print(f"Elite subset: {len(elite_keys)} test matches with a top-5% player\n")
    print(
        f"{'variant':<26}{'Maj+WC':>8}{'better':>8}{'All':>8}{'better':>8}{'Elite':>8}"
        f"{'Littler':>9}{'Humphries':>11}"
    )
    for name, config in VARIANTS.items():
        res = rolling_origin(matches, folds, config)
        pairs = list(zip(baseline, res, strict=True))
        better_main = sum(ll(s, MAIN_METRIC) < ll(b, MAIN_METRIC) for (_, b), (_, s) in pairs)
        better_all = sum(ll(s, "All") < ll(b, "All") for (_, b), (_, s) in pairs)
        preds = walk_forward(matches, config).predictions
        elite = [p.p_model for p in preds if match_key(p.rated.match) in elite_keys]
        elite_ll = -sum(log(max(p, 1e-9)) for p in elite) / len(elite)
        elo, _ = run_elo(matches, config)
        print(
            f"{name:<26}{sum(ll(s, MAIN_METRIC) for _, s in res) / 6:>8.4f}{better_main:>6}/6"
            f"{sum(ll(s, 'All') for _, s in res) / 6:>8.4f}{better_all:>6}/6{elite_ll:>8.4f}"
            f"{elo.rating(littler, on=TODAY):>9.0f}{elo.rating(humphries, on=TODAY):>11.0f}"
        )


if __name__ == "__main__":
    main()
