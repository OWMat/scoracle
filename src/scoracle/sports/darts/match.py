"""Darts match maths: from the chance of winning one leg to the chance of winning a match.

A World Championship match is a race to a number of sets, and each set is a race to 3 legs.
If a player wins each leg with probability p, we can calculate exactly how likely they are to
win a set, and from that the whole match. Longer matches magnify small edges: a 55% leg
winner wins a best-of-13-sets final far more often than 55% of the time.

Simplifications (v1, to revisit as an experiment):
- p is the same for every leg; in reality the player throwing first in a leg has an edge.
- A deciding set is decided like any other set; the "two clear legs" rule is ignored.
"""

from math import comb

from pydantic import BaseModel, ConfigDict, Field

LEGS_PER_SET_TO_WIN = 3  # sets are best of 5 legs


class MatchFormat(BaseModel):
    """A sets-format match, e.g. best of 7 sets = first to 4 sets."""

    model_config = ConfigDict(frozen=True)

    sets_to_win: int = Field(gt=0)
    legs_to_win_set: int = Field(default=LEGS_PER_SET_TO_WIN, gt=0)


def race_win_probability(p: float, wins_needed: int) -> float:
    """Chance of reaching `wins_needed` wins before the opponent does.

    Each "point" (leg or set) is won independently with probability p. We sum over how many
    points the opponent wins first (k = 0 .. wins_needed - 1): our last point must be the
    winning one, and the other points can come in any order.
    """
    if not 0.0 <= p <= 1.0:
        raise ValueError(f"p must be between 0 and 1, got {p}")
    q = 1.0 - p
    return sum(comb(wins_needed - 1 + k, k) * p**wins_needed * q**k for k in range(wins_needed))


def set_win_probability(p_leg: float, legs_to_win: int = LEGS_PER_SET_TO_WIN) -> float:
    """Chance of winning a set, given the chance of winning each leg."""
    return race_win_probability(p_leg, legs_to_win)


def match_win_probability(p_leg: float, match_format: MatchFormat) -> float:
    """Chance of winning a sets-format match, given the chance of winning each leg."""
    p_set = set_win_probability(p_leg, match_format.legs_to_win_set)
    return race_win_probability(p_set, match_format.sets_to_win)


def leg_probability_from_match(
    p_match: float, match_format: MatchFormat, tolerance: float = 1e-10
) -> float:
    """Reverse step: which leg win chance produces this match win chance?

    Useful for odds: bookmakers price a first-round match (best of 5 sets). Translating that
    price to a leg probability lets us predict the same matchup in a longer later round.
    Match win probability rises steadily with p_leg, so a bisection search finds it.
    """
    if not 0.0 <= p_match <= 1.0:
        raise ValueError(f"p_match must be between 0 and 1, got {p_match}")
    low, high = 0.0, 1.0
    while high - low > tolerance:
        mid = (low + high) / 2
        if match_win_probability(mid, match_format) < p_match:
            low = mid
        else:
            high = mid
    return (low + high) / 2
