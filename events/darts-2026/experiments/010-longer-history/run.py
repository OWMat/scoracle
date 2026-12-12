"""Experiment 010: does one more year of history (Nov 2023 - Oct 2024) improve the model?

Experiment 003 found more history didn't help, but that was before the batch-fit starting
ratings (007). Three ways to use the extra year are compared with v1.3.1.

    uv run python events/darts-2026/experiments/010-longer-history/run.py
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

V1_3_1 = EloConfig()  # frozen model v1.3.1 (version darts-elo-v1.3.1)
NOW_FROM, EXTRA_FROM = date(2024, 11, 1), date(2023, 11, 1)
VARIANTS: dict[str, tuple[date, EloConfig]] = {
    "v1.3.1 (data from Nov 2024)": (NOW_FROM, V1_3_1),
    "A: batch fit Nov 23 - Feb 25": (EXTRA_FROM, V1_3_1),
    "B: batch fit Nov 23 - Feb 24": (EXTRA_FROM, replace(V1_3_1, seed_until=date(2024, 3, 1))),
    "C: batch fit Nov 23 - Oct 24": (EXTRA_FROM, replace(V1_3_1, seed_until=date(2024, 11, 1))),
}
TODAY = date(2026, 11, 10)


def tour_vs_outsider(matches: list[Match], config: EloConfig) -> tuple[float, float]:
    predicted, won = [], []
    for p in walk_forward(matches, config).predictions:
        winner_tour = p.rated.winner_tour_matches >= config.tour_player_matches
        loser_tour = p.rated.loser_tour_matches >= config.tour_player_matches
        if winner_tour != loser_tour:
            predicted.append(p.p_model if winner_tour else 1 - p.p_model)
            won.append(winner_tour)
    return sum(predicted) / len(predicted), sum(won) / len(won)


def rank_of(matches: list[Match], config: EloConfig, name: str, names: dict) -> int:
    elo, _ = run_elo(matches, config)
    established = [p for p, n in elo.matches_played.items() if n >= 30]
    established.sort(key=lambda p: -elo.rating(p, on=TODAY))
    return next(i for i, p in enumerate(established, 1) if names.get(p) == name)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    con = connect()
    data = {start: load_matches(con, since=start) for start in (NOW_FROM, EXTRA_FROM)}
    names = dict(
        con.execute(
            "SELECT winner_id, winner_name FROM darts_results "
            "UNION SELECT loser_id, loser_name FROM darts_results"
        ).fetchall()
    )
    con.close()
    print(f"matches: from Nov 2024 {len(data[NOW_FROM])}, from Nov 2023 {len(data[EXTRA_FROM])}\n")

    def ll(scores: dict, group: str) -> float:
        return scores[group]["Elo + format"].log_loss

    folds = quarterly_folds()
    baseline = rolling_origin(data[NOW_FROM], folds, V1_3_1)
    print(
        f"{'variant':<30}{'Maj+WC':>8}{'better':>8}{'All':>8}{'better':>8}"
        f"{'tour vs outsider':>18}{'Littler':>8}{'Evans':>7}"
    )
    for name, (start, config) in VARIANTS.items():
        matches = data[start]
        res = rolling_origin(matches, folds, config)
        pairs = list(zip(baseline, res, strict=True))
        better_main = sum(ll(s, MAIN_METRIC) < ll(b, MAIN_METRIC) for (_, b), (_, s) in pairs)
        better_all = sum(ll(s, "All") < ll(b, "All") for (_, b), (_, s) in pairs)
        predicted, won = tour_vs_outsider(matches, config)
        print(
            f"{name:<30}{sum(ll(s, MAIN_METRIC) for _, s in res) / 6:>8.4f}{better_main:>6}/6"
            f"{sum(ll(s, 'All') for _, s in res) / 6:>8.4f}{better_all:>6}/6"
            f"{f'{predicted:.1%} / {won:.1%}':>18}"
            f"{rank_of(matches, config, 'Luke Littler', names):>8}"
            f"{rank_of(matches, config, 'Ricky Evans', names):>7}"
        )


if __name__ == "__main__":
    main()
