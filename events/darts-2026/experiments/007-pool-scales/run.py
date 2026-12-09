"""Experiment 007: putting amateur pools and the tour on the same scale.

A. Newcomers who enter via minor events (qualifiers) start below 1500.
B. Minor-event matches between a tour player and an outsider count fully (cross-pool K).
C. Starting ratings from a batch (Bradley-Terry) fit of the warm-up period Nov 2024 - Feb
   2025; players who appear later start at the typical outsider rating from that fit.

    uv run python events/darts-2026/experiments/007-pool-scales/run.py
"""

import sys
from dataclasses import replace
from datetime import date

from scoracle.core.db import connect
from scoracle.sports.darts.backtest import load_matches
from scoracle.sports.darts.elo import EloConfig, Match, run_elo
from scoracle.sports.darts.walkforward import (
    MAIN_METRIC,
    quarterly_folds,
    rolling_origin,
    walk_forward,
)

V1 = EloConfig(
    seed_until=None, mov_weight=0, elite_rating=None
)  # frozen model v1 (git tag darts-elo-v1)
SEED = date(2025, 3, 1)  # end of the warm-up period, which is never evaluated
VARIANTS = {
    "v1 (baseline)": V1,
    "A: start minor 1400": replace(V1, start_minor=1400),
    "A: start minor 1300": replace(V1, start_minor=1300),
    "B: cross-pool K 24": replace(V1, k_cross_pool=24),
    "B: cross-pool K 48": replace(V1, k_cross_pool=48),
    "C: batch seed": replace(V1, seed_until=SEED),
    "C+B: seed + K 24": replace(V1, seed_until=SEED, k_cross_pool=24),
    "C+B: seed + K 48": replace(V1, seed_until=SEED, k_cross_pool=48),
}
PLAYERS = {"pl_JWYNCD": "Ricky Evans", "pl_ZJRTY0": "Ian White"}
TODAY = date(2026, 11, 9)


def tour_vs_outsider(matches: list[Match], config: EloConfig) -> tuple[int, float, float]:
    """Test-period matches between a tour player and an outsider (decided before each match):
    model's average chance for the tour player vs how often the tour player won."""
    result = walk_forward(matches, config)
    threshold = config.tour_player_matches
    predicted, won = [], []
    for p in result.predictions:
        winner_tour = p.rated.winner_tour_matches >= threshold
        loser_tour = p.rated.loser_tour_matches >= threshold
        if winner_tour != loser_tour:
            predicted.append(p.p_model if winner_tour else 1 - p.p_model)
            won.append(winner_tour)
    return len(won), sum(predicted) / len(predicted), sum(won) / len(won)


def established_rank(matches: list[Match], config: EloConfig, player: str) -> int:
    elo, _ = run_elo(matches, config)
    established = [p for p, n in elo.matches_played.items() if n >= 30]
    ranked = sorted(established, key=lambda p: -elo.rating(p, on=TODAY))
    return ranked.index(player) + 1


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    con = connect()
    matches = load_matches(con)
    con.close()
    folds = quarterly_folds()

    def ll(scores: dict, group: str) -> float:
        return scores[group]["Elo + format"].log_loss

    baseline = rolling_origin(matches, folds, V1)
    print(
        f"{'variant':<22}{'Maj+WC':>8}{'better':>8}{'All':>8}{'better':>8}"
        f"{'tour vs outsider: predicted / won':>36}{'Evans':>7}{'White':>7}"
    )
    for name, config in VARIANTS.items():
        res = rolling_origin(matches, folds, config)
        pairs = list(zip(baseline, res, strict=True))
        d_main = [ll(s, MAIN_METRIC) - ll(b, MAIN_METRIC) for (_, b), (_, s) in pairs]
        d_all = [ll(s, "All") - ll(b, "All") for (_, b), (_, s) in pairs]
        mean_main = sum(ll(s, MAIN_METRIC) for _, s in res) / len(res)
        mean_all = sum(ll(s, "All") for _, s in res) / len(res)
        n, predicted, won = tour_vs_outsider(matches, config)
        ranks = [established_rank(matches, config, p) for p in PLAYERS]
        print(
            f"{name:<22}{mean_main:>8.4f}{sum(d < 0 for d in d_main):>6}/6"
            f"{mean_all:>8.4f}{sum(d < 0 for d in d_all):>6}/6"
            f"{f'{predicted:.1%} / {won:.1%} (n={n})':>36}{ranks[0]:>7}{ranks[1]:>7}"
        )
    print("\n'better' = quarters where the variant beats v1; Evans/White = rank among players")
    print("with 30+ matches (world ranking: Evans #52, White #57)")


if __name__ == "__main__":
    main()
