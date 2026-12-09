"""Experiment 006: a separate Elo-to-leg conversion for stage matches, tested with
rolling-origin evaluation (six consecutive quarters). Also re-tests experiment 005's
per-player stage offsets the same way.

    uv run python events/darts-2026/experiments/006-stage-conversion/run.py
"""

import sys

from scoracle.core.db import connect
from scoracle.sports.darts.backtest import load_matches
from scoracle.sports.darts.elo import EloConfig
from scoracle.sports.darts.walkforward import (
    MAIN_METRIC,
    quarterly_folds,
    rolling_origin,
    walk_forward,
)

# Settings after experiment 004, pinned so this run stays reproducible.
BASE = EloConfig(
    elite_rating=None,
    k_major=48,
    inactivity_grace_days=60,
    inactivity_half_life_days=180,
    seed_until=None,
    mov_weight=0,
)
VARIANTS = {
    "separate stage conversion": {"separate_stage_scale": True},
    "stage offsets per player (005)": {"k_stage": 4},
}


def log_loss(scores: dict, group: str) -> float | None:
    return scores[group]["Elo + format"].log_loss if group in scores else None


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    con = connect()
    matches = load_matches(con)
    con.close()
    folds = quarterly_folds()
    baseline = rolling_origin(matches, folds, BASE)

    print("Baseline per fold (log loss, Elo + format)")
    print(f"{'fold':<20}{'n Maj+WC':>9}{'Maj+WC':>9}{'n All':>7}{'All':>8}")
    for fold, scores in baseline:
        n_main = scores[MAIN_METRIC]["coin flip"].n if MAIN_METRIC in scores else 0
        main = log_loss(scores, MAIN_METRIC)
        main_text = "-" if main is None else f"{main:.4f}"
        print(
            f"{fold.name:<20}{n_main:>9}{main_text:>9}"
            f"{scores['All']['coin flip'].n:>7}{log_loss(scores, 'All'):>8.4f}"
        )

    for name, options in VARIANTS.items():
        results = rolling_origin(matches, folds, BASE, **options)
        print(f"\n{name}: change vs baseline per fold (negative = better)")
        print(f"{'fold':<20}{'Δ Maj+WC':>10}{'Δ All':>10}")
        deltas_main, deltas_all = [], []
        for (fold, base_scores), (_, scores) in zip(baseline, results, strict=True):
            d_all = log_loss(scores, "All") - log_loss(base_scores, "All")
            deltas_all.append(d_all)
            main, base_main = log_loss(scores, MAIN_METRIC), log_loss(base_scores, MAIN_METRIC)
            if main is None:
                print(f"{fold.name:<20}{'-':>10}{d_all:>+10.4f}")
                continue
            deltas_main.append(main - base_main)
            print(f"{fold.name:<20}{main - base_main:>+10.4f}{d_all:>+10.4f}")
        better_main = sum(d < 0 for d in deltas_main)
        better_all = sum(d < 0 for d in deltas_all)
        print(
            f"{'mean':<20}{sum(deltas_main) / len(deltas_main):>+10.4f}"
            f"{sum(deltas_all) / len(deltas_all):>+10.4f}"
        )
        print(
            f"better in {better_main}/{len(deltas_main)} folds (Maj+WC), "
            f"{better_all}/{len(deltas_all)} folds (All)"
        )

    result = walk_forward(matches, BASE, separate_stage_scale=True)
    print(
        f"\nFitted conversions (Mar-Jun 2025): floor scale {result.scale:.0f}, "
        f"stage scale {result.stage_scale:.0f}  (lower = favourites win legs more often)"
    )


if __name__ == "__main__":
    main()
