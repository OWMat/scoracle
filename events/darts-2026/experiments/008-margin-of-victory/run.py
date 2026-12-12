"""Experiment 008: does the margin of victory (6-0 vs 6-5) improve the darts Elo?

uv run python events/darts-2026/experiments/008-margin-of-victory/run.py
"""

import sys
from dataclasses import replace

from scoracle.core.db import connect
from scoracle.sports.darts.backtest import load_matches
from scoracle.sports.darts.elo import EloConfig, Match
from scoracle.sports.darts.walkforward import (
    MAIN_METRIC,
    quarterly_folds,
    rolling_origin,
    walk_forward,
)

V1_1 = EloConfig(mov_weight=0, elite_rating=None)  # model v1.1 (version darts-elo-v1.1)
VARIANTS = {
    "v1.1 (win/loss only)": V1_1,
    "margin, gentle (0.5)": replace(V1_1, mov_weight=0.5),
    "margin, medium (1.0)": replace(V1_1, mov_weight=1.0),
    "margin, strong (1.5)": replace(V1_1, mov_weight=1.5),
    "margin, 2.0": replace(V1_1, mov_weight=2.0),
    "margin, 3.0": replace(V1_1, mov_weight=3.0),
}


def tour_vs_outsider(matches: list[Match], config: EloConfig) -> tuple[float, float]:
    result = walk_forward(matches, config)
    predicted, won = [], []
    for p in result.predictions:
        winner_tour = p.rated.winner_tour_matches >= config.tour_player_matches
        loser_tour = p.rated.loser_tour_matches >= config.tour_player_matches
        if winner_tour != loser_tour:
            predicted.append(p.p_model if winner_tour else 1 - p.p_model)
            won.append(winner_tour)
    return sum(predicted) / len(predicted), sum(won) / len(won)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    con = connect()
    matches = load_matches(con)
    con.close()
    folds = quarterly_folds()

    def ll(scores: dict, group: str) -> float:
        return scores[group]["Elo + format"].log_loss

    baseline = rolling_origin(matches, folds, V1_1)
    print(
        f"{'variant':<24}{'Maj+WC':>8}{'better':>8}{'All':>8}{'better':>8}{'tour vs outsider':>20}"
    )
    for name, config in VARIANTS.items():
        res = rolling_origin(matches, folds, config)
        pairs = list(zip(baseline, res, strict=True))
        better_main = sum(ll(s, MAIN_METRIC) < ll(b, MAIN_METRIC) for (_, b), (_, s) in pairs)
        better_all = sum(ll(s, "All") < ll(b, "All") for (_, b), (_, s) in pairs)
        predicted, won = tour_vs_outsider(matches, config)
        print(
            f"{name:<24}{sum(ll(s, MAIN_METRIC) for _, s in res) / 6:>8.4f}{better_main:>6}/6"
            f"{sum(ll(s, 'All') for _, s in res) / 6:>8.4f}{better_all:>6}/6"
            f"{f'{predicted:.1%} / {won:.1%}':>20}"
        )


if __name__ == "__main__":
    main()
