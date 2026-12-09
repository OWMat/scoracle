"""From Elo gap to leg win probability, and evaluating the forecasts.

Elo says how much stronger one player is, but our tournament model needs the chance of
winning a single *leg*. We assume

    p_leg = 1 / (1 + 10 ** (-elo_gap / scale))

and learn `scale` from regular leg-format matches. A 6-4 win is more likely when p_leg is
high: in a race to 6 legs where the loser won 4, the chance of that exact score is
C(6 - 1 + 4, 4) * p^6 * (1 - p)^4. We pick the scale that makes the observed scores most
likely (maximum likelihood).
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from math import comb, log

from scoracle.sports.darts.elo import RatedMatch


def leg_probability(elo_gap: float, scale: float) -> float:
    return 1.0 / (1.0 + 10 ** (-elo_gap / scale))


def exact_score_log_likelihood(p_leg: float, winner_legs: int, loser_legs: int) -> float:
    """Log-probability that the player with leg chance p wins a race to winner_legs, and the
    opponent wins loser_legs on the way."""
    p = min(max(p_leg, 1e-9), 1 - 1e-9)
    return (
        log(comb(winner_legs - 1 + loser_legs, loser_legs))
        + winner_legs * log(p)
        + loser_legs * log(1 - p)
    )


def negative_log_likelihood(scale: float, matches: Sequence[RatedMatch]) -> float:
    return -sum(
        exact_score_log_likelihood(
            leg_probability(m.rating_gap, scale), m.match.winner_score, m.match.loser_score
        )
        for m in matches
    )


def minimize_1d(
    objective: Callable[[float], float],
    low: float = 100.0,
    high: float = 5000.0,
    tolerance: float = 1.0,
) -> float:
    """Golden-section search: find the x in [low, high] with the lowest objective.

    Works when the objective has a single lowest point: we repeatedly shrink the interval
    around it, a bit like a bisection search.
    """
    ratio = (5**0.5 - 1) / 2
    a, b = low, high
    c, d = b - ratio * (b - a), a + ratio * (b - a)
    while b - a > tolerance:
        if objective(c) < objective(d):
            b = d
        else:
            a = c
        c, d = b - ratio * (b - a), a + ratio * (b - a)
    return (a + b) / 2


def fit_scale(matches: Sequence[RatedMatch]) -> float:
    """Scale that makes the observed exact leg scores most likely."""
    return minimize_1d(lambda scale: negative_log_likelihood(scale, matches))


def fit_scale_to_outcomes[T](
    matches: Sequence[T], p_winner: Callable[[T, float], float | None]
) -> float:
    """Scale that makes the observed *match results* most likely.

    Fits the whole chain (Elo gap -> leg chance -> match chance in that format) to what we
    actually forecast: who wins. If legs within a match aren't independent, this
    automatically makes long-match forecasts less extreme than the exact-score fit would.
    """

    def objective(scale: float) -> float:
        probs = (p_winner(m, scale) for m in matches)
        return -sum(log(min(max(p, 1e-9), 1 - 1e-9)) for p in probs if p is not None)

    return minimize_1d(objective)


@dataclass(frozen=True)
class ForecastScore:
    """How good were probabilistic forecasts? Each forecast is P(actual winner wins)."""

    n: int
    log_loss: float  # lower is better; 0.693 = coin flip
    brier: float  # lower is better; 0.25 = coin flip
    accuracy: float  # share of matches where the favourite won


def score_forecasts(p_winner: Sequence[float]) -> ForecastScore:
    clipped = [min(max(p, 1e-9), 1 - 1e-9) for p in p_winner]
    n = len(clipped)
    return ForecastScore(
        n=n,
        log_loss=-sum(log(p) for p in clipped) / n,
        brier=sum((1 - p) ** 2 for p in clipped) / n,
        accuracy=sum(p > 0.5 for p in clipped) / n,
    )
