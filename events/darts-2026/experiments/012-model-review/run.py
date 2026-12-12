"""Experiment 012: is the frozen Elo (v1.3.1) sound? A review, not a new model.

Four checks on the walk-forward test period (July 2025 - November 2026):
1. Calibration: when the model says X%, does the favourite win X% of the time?
2. Sharpness: would stretching or shrinking every forecast have scored better?
3. Match length: is the model equally reliable in short and long matches?
4. Form: does a player's recent over- or under-performance still predict the next match?
   If so, the ratings react too slowly (or too fast, if the effect is negative).

    uv run python events/darts-2026/experiments/012-model-review/run.py
"""

import sys
from collections import defaultdict, deque
from math import exp, log

from scoracle.core.db import connect
from scoracle.sports.darts.backtest import is_leg_format, load_matches
from scoracle.sports.darts.calibration import minimize_1d
from scoracle.sports.darts.elo import (
    WORLD_CHAMPIONSHIP_ID,
    EloConfig,
    expected_score,
    match_level,
    run_elo,
)
from scoracle.sports.darts.walkforward import Prediction, walk_forward

V1_3_1 = EloConfig()  # frozen model (version darts-elo-v1.3.1)
MAJOR_GROUPS = ("Majors", "World Championship")
BANDS = [(0.5, 0.55), (0.55, 0.6), (0.6, 0.7), (0.7, 0.8), (0.8, 0.9), (0.9, 1.01)]
FORM_MATCHES = 10


def log_loss(probabilities: list[float]) -> float:
    return -sum(log(min(max(p, 1e-9), 1 - 1e-9)) for p in probabilities) / len(probabilities)


def stretched(p: float, factor: float) -> float:
    """The same forecast with its log-odds multiplied by `factor` (1 = unchanged)."""
    p = min(max(p, 1e-9), 1 - 1e-9)
    return 1.0 / (1.0 + exp(-factor * log(p / (1 - p))))


def calibration(title: str, predictions: list[Prediction]) -> None:
    print(f"\n{title} ({len(predictions)} matches)")
    print(f"{'model says':<14}{'matches':>8}{'predicted':>11}{'favourite won':>15}")
    for low, high in BANDS:
        band = [p.p_model for p in predictions if low <= max(p.p_model, 1 - p.p_model) < high]
        if band:
            predicted = sum(max(p, 1 - p) for p in band) / len(band)
            won = sum(p > 0.5 for p in band) / len(band)
            print(
                f"{f'{low:.0%}-{min(high, 1):.0%}':<14}{len(band):>8}{predicted:>11.1%}{won:>15.1%}"
            )


def sharpness(title: str, predictions: list[Prediction]) -> None:
    probs = [p.p_model for p in predictions]
    best = minimize_1d(
        lambda f: log_loss([stretched(p, f) for p in probs]), low=0.3, high=2.0, tolerance=0.002
    )
    gain = log_loss(probs) - log_loss([stretched(p, best) for p in probs])
    print(f"{title:<28}best stretch factor {best:.2f}  (log loss gain {gain:.4f})")


def length_group(prediction: Prediction) -> str | None:
    match = prediction.rated.match
    if match.competition_id == WORLD_CHAMPIONSHIP_ID:
        return "World Championship (sets)"
    if not is_leg_format(match):
        return None
    if match.winner_score <= 6:
        return "first to 6 legs or fewer"
    return "first to 7-9 legs" if match.winner_score <= 9 else "first to 10+ legs"


def by_match_length(predictions: list[Prediction]) -> None:
    groups: dict[str, list[float]] = defaultdict(list)
    for p in predictions:
        group = length_group(p)
        if group:
            groups[group].append(p.p_model)
    print(f"\n{'match length':<28}{'matches':>8}{'predicted':>11}{'fav. won':>10}{'stretch':>9}")
    for name, probs in sorted(groups.items()):
        predicted = sum(max(p, 1 - p) for p in probs) / len(probs)
        won = sum(p > 0.5 for p in probs) / len(probs)
        best = minimize_1d(
            lambda f, probs=probs: log_loss([stretched(p, f) for p in probs]),
            low=0.3,
            high=2.0,
            tolerance=0.002,
        )
        print(f"{name:<28}{len(probs):>8}{predicted:>11.1%}{won:>10.1%}{best:>9.2f}")


def form_check(matches: list) -> None:
    """Split matches by which player has been beating expectations lately (average of
    result - expected over their last 10 matches). If Elo uses results efficiently, the
    in-form player wins exactly as often as the ratings say."""
    _, history = run_elo(matches, V1_3_1)
    recent: dict[str, deque[float]] = defaultdict(lambda: deque(maxlen=FORM_MATCHES))
    rows = []  # (form gap in favour of the in-form player, predicted, won)
    test_from = walk_forward.__defaults__[2]
    for rated in history:
        m = rated.match
        p_winner = expected_score(rated.winner_rating, rated.loser_rating)
        full = all(len(recent[p]) == FORM_MATCHES for p in (m.winner, m.loser))
        if full and m.played_on >= test_from and match_level(m) != "minor":
            form_winner = sum(recent[m.winner]) / FORM_MATCHES
            form_loser = sum(recent[m.loser]) / FORM_MATCHES
            winner_in_form = form_winner > form_loser
            rows.append(
                (
                    abs(form_winner - form_loser),
                    p_winner if winner_in_form else 1 - p_winner,
                    winner_in_form,
                )
            )
        recent[m.winner].append(1 - p_winner)
        recent[m.loser].append(-(1 - p_winner))
    rows.sort()
    third = len(rows) // 3
    print(
        f"\nForm over the last {FORM_MATCHES} matches: does the in-form player win more than rated?"
    )
    print(f"{'form difference':<18}{'matches':>8}{'predicted':>11}{'in-form won':>13}")
    for name, part in (
        ("small", rows[:third]),
        ("medium", rows[third : 2 * third]),
        ("large", rows[2 * third :]),
    ):
        predicted = sum(r[1] for r in part) / len(part)
        won = sum(r[2] for r in part) / len(part)
        print(f"{name:<18}{len(part):>8}{predicted:>11.1%}{won:>13.1%}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    con = connect()
    matches = load_matches(con)
    con.close()
    predictions = walk_forward(matches, V1_3_1).predictions
    majors = [p for p in predictions if p.group in MAJOR_GROUPS]

    calibration("All tour-level matches", predictions)
    calibration("Majors + World Championship", majors)
    print()
    sharpness("All tour-level matches", predictions)
    sharpness("Majors + World Championship", majors)
    by_match_length(predictions)
    form_check(matches)


if __name__ == "__main__":
    main()
