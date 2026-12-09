"""Starting ratings from a batch fit (Bradley-Terry), instead of 1500 for everyone.

Elo learns step by step, one match at a time. When groups of players rarely meet (tour
pros vs regional amateurs), it barely learns how the groups compare, so both drift around
the shared starting value of 1500. A batch fit looks at *all* matches of a period at once and
uses every connection between the groups to put them on one scale.

Model (Bradley-Terry on the Elo scale): P(A beats B) = 1 / (1 + 10 ** ((r_B - r_A) / 400)).
We find the ratings that make the observed results most likely, with a mild pull towards
1500 (a "prior") so that players with only wins or only losses stay finite.
"""

from collections import defaultdict
from collections.abc import Sequence
from math import log
from statistics import median

from scoracle.sports.darts.elo import Match, expected_score, match_level

ELO_SLOPE = log(10) / 400  # d expected_score / d rating gap, at an even match


def fit_bradley_terry(
    matches: Sequence[Match],
    centre: float = 1500.0,
    prior_strength: float = 2.0,
    iterations: int = 300,
) -> dict[str, float]:
    """Ratings that best explain all results at once (maximum likelihood with a prior).

    `prior_strength` acts like that many imaginary draws against a 1500 player, so a player
    with three wins and no losses ends up clearly above 1500, but not infinitely high.
    """
    players = {p for m in matches for p in (m.winner, m.loser)}
    ratings = dict.fromkeys(players, centre)
    games = defaultdict(int)
    for m in matches:
        games[m.winner] += 1
        games[m.loser] += 1
    for _ in range(iterations):
        surprise = defaultdict(float)  # sum of (actual - expected) per player
        for m in matches:
            s = 1.0 - expected_score(ratings[m.winner], ratings[m.loser])
            surprise[m.winner] += s
            surprise[m.loser] -= s
        for p in players:
            # imaginary draws against `centre` pull towards it
            pull = prior_strength * (0.5 - expected_score(ratings[p], centre))
            step = (surprise[p] + pull) / (ELO_SLOPE * 0.25 * (games[p] + prior_strength))
            ratings[p] += max(-100.0, min(100.0, step))
    return ratings


def outsider_start(matches: Sequence[Match], ratings: dict[str, float]) -> float:
    """Typical rating of a player who only played minor events in the seed period: the
    best guess for a newcomer who first appears later (usually via a qualifier)."""
    tour_players = {
        p for m in matches if match_level(m) in ("tour", "major") for p in (m.winner, m.loser)
    }
    outsiders = [r for p, r in ratings.items() if p not in tour_players]
    return median(outsiders) if outsiders else 1500.0
