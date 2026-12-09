"""The validation numbers of the darts model, recomputed and written to a report file.

    uv run python scripts/darts/validation_report.py

Walk-forward test (1 July 2025 to 1 November 2026, conversion fitted on match outcomes
before it) for each released model version and the plain Elo baseline, a paired bootstrap of
the gains between versions on majors + World Championship, and the calibration of the frozen
model.
Writes events/darts-2026/reports/darts-validation.json, which the website reads for its
validation tables and figures. Takes a few minutes.
"""

import json
import random
import sys
from math import log

from event import REPORTS

from scoracle.core.db import connect
from scoracle.sports.darts.backtest import load_matches
from scoracle.sports.darts.elo import EloConfig
from scoracle.sports.darts.walkforward import VALIDATION_TEST_TO, Prediction, walk_forward

OUT = REPORTS / "darts-validation.json"
MAIN_GROUPS = ("Majors", "World Championship")
# Each released version, rebuilt by switching later additions off (as the experiments pin
# their baselines). The plain Elo is set up like most public darts ratings: everyone starts
# at 1500, K 32 at majors and 24 elsewhere, and its own expected-score formula.
PLAIN = EloConfig(
    k_major=32,
    k_tour=24,
    k_minor=24,
    inactivity_grace_days=None,
    seed_until=None,
    mov_weight=0.0,
    elite_rating=None,
)
VERSIONS = {
    "v1": EloConfig(seed_until=None, mov_weight=0.0, elite_rating=None),
    "v1.1": EloConfig(mov_weight=0.0, elite_rating=None),
    "v1.2": EloConfig(elite_rating=None),
    "v1.3.1": EloConfig(),
}
COMPARISONS = [("v1.3.1", "plain"), ("v1.1", "v1"), ("v1.2", "v1.1"), ("v1.3.1", "v1.2")]
CALIBRATION_BANDS = [
    (0.50, 0.55),
    (0.55, 0.60),
    (0.60, 0.70),
    (0.70, 0.80),
    (0.80, 0.90),
    (0.90, 1.0),
]
RESAMPLES = 2000
SEED = 2026


def log_loss(probabilities: list[float]) -> float:
    return -sum(log(p) for p in probabilities) / len(probabilities)


def summary(probabilities: list[float]) -> dict:
    """Mean log loss and the share of matches the favourite won (p: chance of the winner)."""
    return {
        "log_loss": round(log_loss(probabilities), 4),
        "favourite_won": round(sum(p > 0.5 for p in probabilities) / len(probabilities), 4),
    }


def bootstrap(new: list[float], old: list[float], rng: random.Random) -> dict:
    """Paired bootstrap of the gain in mean log loss (positive: `new` is better)."""
    diffs = [log(n) - log(o) for n, o in zip(new, old, strict=True)]
    size = len(diffs)
    gains = sorted(
        sum(diffs[rng.randrange(size)] for _ in range(size)) / size for _ in range(RESAMPLES)
    )
    return {
        "gain": round(sum(diffs) / size, 4),
        "low": round(gains[int(0.025 * RESAMPLES) - 1], 4),
        "high": round(gains[int(0.975 * RESAMPLES) - 1], 4),
        "share_better": round(sum(g > 0 for g in gains) / RESAMPLES, 2),
    }


def calibration(predictions: list[Prediction]) -> list[dict]:
    favourites = [(max(p.p_model, 1 - p.p_model), p.p_model >= 0.5) for p in predictions]
    bands = []
    for low, high in CALIBRATION_BANDS:
        chosen = [(q, won) for q, won in favourites if low <= q < high or (high == 1.0 and q == 1)]
        bands.append(
            {
                "band": f"{low:.0%}–{high:.0%}",
                "matches": len(chosen),
                "predicted": round(sum(q for q, _ in chosen) / len(chosen), 4),
                "won": round(sum(won for _, won in chosen) / len(chosen), 4),
            }
        )
    return bands


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    con = connect()
    matches = load_matches(con)
    con.close()

    plain = walk_forward(matches, PLAIN, test_to=VALIDATION_TEST_TO).predictions
    runs = {
        name: walk_forward(matches, config, test_to=VALIDATION_TEST_TO).predictions
        for name, config in VERSIONS.items()
    }
    reference = [(p.rated.match.played_on, p.rated.match.winner) for p in runs["v1.3.1"]]
    for predictions in [plain, *runs.values()]:  # the same matches in the same order
        assert [(p.rated.match.played_on, p.rated.match.winner) for p in predictions] == reference
    main_idx = [i for i, p in enumerate(runs["v1.3.1"]) if p.group in MAIN_GROUPS]

    # The chance each model gave to the winner: the plain Elo with its own formula.
    chances = {"plain": [p.p_plain for p in plain]} | {
        name: [p.p_model for p in predictions] for name, predictions in runs.items()
    }
    models = {
        name: {
            "main": summary([values[i] for i in main_idx]),
            "all": summary(values),
        }
        for name, values in chances.items()
    }
    rng = random.Random(SEED)
    gains = [
        {"new": new, "old": old}
        | bootstrap([chances[new][i] for i in main_idx], [chances[old][i] for i in main_idx], rng)
        for new, old in COMPARISONS
    ]
    frozen = runs["v1.3.1"]
    world_championship = [p.p_model for p in frozen if p.group == "World Championship"]
    report = {
        "test_period": f"2025-07-01 to {VALIDATION_TEST_TO}",
        "matches": {"all": len(frozen), "main": len(main_idx)},
        "models": models,
        "bootstrap": {"resamples": RESAMPLES, "seed": SEED, "comparisons": gains},
        "calibration": calibration(frozen),
        "world_championship": {
            "matches": len(world_championship),
            "predicted": round(
                sum(max(p, 1 - p) for p in world_championship) / len(world_championship), 4
            ),
            "won": round(sum(p > 0.5 for p in world_championship) / len(world_championship), 4),
        },
    }
    OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print(f"\nWritten to {OUT}")


if __name__ == "__main__":
    main()
