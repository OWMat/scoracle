"""Bookmaker odds: from prices to probabilities, and blending them with the model.

Decimal odds of 1.25 mean: stake 1, get 1.25 back if the player wins. The "implied
probability" is 1 / odds = 80%. Both players' implied probabilities add up to more than
100%; the surplus is the bookmaker's margin.

The margin is removed with Shin's method (Shin 1993), which for a market with two outcomes
is the same as taking half the margin off each player (Clarke, Kovalchik and Ingram 2017).
Dividing by the sum, the usual shortcut, leaves the outsider too high, because bookmakers
put more of their margin on outsiders (the favourite-longshot bias). References and the
size of the difference: events/darts-2026/experiments/015-margin-removal/README.md.

Blending happens on the log-odds scale (logit): there, moving from 50% to 60% is about as
big a step as from 90% to 93%, which matches how evidence adds up. A plain average of
probabilities would treat those steps as very different.
"""

from collections.abc import Sequence
from math import exp, log
from statistics import median


def normalised_probability(odds_a: float, odds_b: float) -> float:
    """P(A wins) with the margin removed in proportion: each implied probability divided by
    their sum. Kept for comparison; the forecast uses `implied_probability`."""
    raw_a, raw_b = _raw_probabilities(odds_a, odds_b)
    return raw_a / (raw_a + raw_b)


def implied_probability(odds_a: float, odds_b: float) -> float:
    """P(A wins) from decimal odds for both players, with the bookmaker's margin removed by
    Shin's method: half the margin is taken off each player.

    The result is (1 + 1/odds_a - 1/odds_b) / 2, which lies strictly between 0 and 1 for
    any pair of decimal odds above 1.
    """
    raw_a, raw_b = _raw_probabilities(odds_a, odds_b)
    return raw_a - (raw_a + raw_b - 1.0) / 2.0


def _raw_probabilities(odds_a: float, odds_b: float) -> tuple[float, float]:
    if odds_a <= 1.0 or odds_b <= 1.0:
        raise ValueError(f"decimal odds must be above 1, got {odds_a} and {odds_b}")
    return 1.0 / odds_a, 1.0 / odds_b


def consensus(probabilities: Sequence[float]) -> float:
    """One market view from several bookmakers: the median, so one odd price can't pull it."""
    if not probabilities:
        raise ValueError("no bookmaker probabilities given")
    return median(probabilities)


def logit(p: float) -> float:
    p = min(max(p, 1e-9), 1 - 1e-9)
    return log(p / (1 - p))


def logistic(x: float) -> float:
    return 1.0 / (1.0 + exp(-x))


def blend(p_model: float, p_market: float, market_weight: float) -> float:
    """Weighted average of model and market on the log-odds scale.

    market_weight 0 = model only, 1 = market only.
    """
    if not 0.0 <= market_weight <= 1.0:
        raise ValueError(f"market_weight must be between 0 and 1, got {market_weight}")
    return logistic(market_weight * logit(p_market) + (1 - market_weight) * logit(p_model))
