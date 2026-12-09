"""Experiment 014: should ratings move *inside* a simulated tournament?

The simulation uses each player's rating from before the tournament for all seven rounds.
In reality we learn during a tournament: a qualifier who wins twice is probably better than
we thought. If that matters, every simulated tournament should update ratings after each
simulated match ("hot" simulation, as FiveThirtyEight did for their sports forecasts).

Part 1 (history): for every major in the test period, forecast the later matches twice,
with ratings frozen at the player's first match of that tournament and with ratings updated
by the frozen Elo after every match. Which is better, and what mix of the two is best?

    uv run python events/darts-2026/experiments/014-ratings-move-during-tournament/run.py
"""

import random
import sys
from collections import defaultdict
from datetime import date
from math import log

from scoracle.core.db import connect
from scoracle.sports.darts.backtest import load_matches
from scoracle.sports.darts.elo import WORLD_CHAMPIONSHIP_ID, EloConfig
from scoracle.sports.darts.walkforward import Prediction, format_aware_probability, walk_forward

V1_3_1 = EloConfig()  # frozen model (git tag darts-elo-v1.3.1)
MAJOR_GROUPS = ("Majors", "World Championship")
NEW_EDITION_AFTER_DAYS = 4  # a longer gap within one competition starts a new tournament
PREMIER_LEAGUE = "cp_ATC49K"  # weekly league nights, not one knockout tournament
MIXES = [0.0, 0.5, 1.0, 1.5, 2.0]  # 0 = frozen at the start, 1 = the Elo's own updates


def log_loss(probabilities: list[float]) -> float:
    return -sum(log(min(max(p, 1e-9), 1 - 1e-9)) for p in probabilities) / len(probabilities)


def later_matches(predictions: list[Prediction]) -> list[tuple[Prediction, float]]:
    """Matches in which both players already played in the same tournament, each with the
    rating gap (winner minus loser) as it was at their first match of that tournament."""
    last_day: dict[str, date] = {}
    edition: dict[str, int] = defaultdict(int)
    first_rating: dict[tuple[str, int, str], float] = {}
    rows = []
    for p in predictions:
        match = p.rated.match
        competition = match.competition_id
        if competition in last_day and (
            (match.played_on - last_day[competition]).days > NEW_EDITION_AFTER_DAYS
        ):
            edition[competition] += 1
        last_day[competition] = match.played_on
        winner_key = (competition, edition[competition], match.winner)
        loser_key = (competition, edition[competition], match.loser)
        if winner_key in first_rating and loser_key in first_rating:
            rows.append((p, first_rating[winner_key] - first_rating[loser_key]))
        first_rating.setdefault(winner_key, p.rated.winner_rating)
        first_rating.setdefault(loser_key, p.rated.loser_rating)
    return rows


def compare(title: str, rows: list[tuple[Prediction, float]], scale: float) -> None:
    cells = []
    for mix in MIXES:
        probs = []
        for p, frozen_gap in rows:
            gap = frozen_gap + mix * (p.rated.rating_gap - frozen_gap)
            probs.append(format_aware_probability(gap, p.rated.match, scale))
        cells.append(f"{log_loss(probs):>9.4f}")
    print(f"{title:<34}{len(rows):>6}" + "".join(cells))


def how_sure(rows: list[tuple[Prediction, float]], scale: float, resamples: int = 2000) -> None:
    """Bootstrap: redraw the matches at random many times; how often do updated ratings
    (x1) beat frozen ratings (x0)?"""
    gains = []
    for p, frozen_gap in rows:
        frozen = format_aware_probability(frozen_gap, p.rated.match, scale)
        gains.append(log(p.p_model) - log(frozen))
    rng = random.Random(14)
    wins = sum(sum(rng.choices(gains, k=len(gains))) > 0 for _ in range(resamples))
    mean_gain = sum(gains) / len(gains)
    print(
        f"Updated beats frozen by {mean_gain:.4f} per match, in {wins / resamples:.0%} of resamples"
    )


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    con = connect()
    matches = load_matches(con)
    con.close()
    result = walk_forward(matches, V1_3_1)
    majors = [
        p
        for p in result.predictions
        if p.group in MAJOR_GROUPS and p.rated.match.competition_id != PREMIER_LEAGUE
    ]
    rows = later_matches(majors)
    print("Log loss on later matches of a tournament, by how much ratings move during it")
    print(f"{'':<34}{'n':>6}" + "".join(f"{f'x{mix:g}':>9}" for mix in MIXES))
    compare("All majors (no Premier League)", rows, result.scale)
    world = [r for r in rows if r[0].rated.match.competition_id == WORLD_CHAMPIONSHIP_ID]
    compare("World Championship 2025/26", world, result.scale)
    compare("Other majors", [r for r in rows if r not in world], result.scale)
    for half, keep in (("first half of test period", True), ("second half", False)):
        cut = date(2026, 3, 1)
        compare(half, [r for r in rows if (r[0].rated.match.played_on < cut) == keep], result.scale)
    print()
    how_sure(rows, result.scale)
    moved = [abs(p.rated.rating_gap - gap) for p, gap in rows]
    average = sum(moved) / len(moved)
    print(f"Average change in the rating gap since the tournament began: {average:.0f} Elo")


if __name__ == "__main__":
    main()
