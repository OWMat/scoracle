"""Scorito darts manager game: expected points, team selection and captain advice.

Points are earned per match won, and depend on the round and the player's category
(lower categories pay more). So a player's value is:

    expected points = sum over rounds of P(wins their match in that round) * points[round][cat]

Team selection: with a fixed number of players per category and no budget, picking the
players with the highest expected points within each category is optimal. If the real rules
add a budget or flexible ranges, this becomes an integer program (e.g. with PuLP).

The captain (one per round, points multiplied) can't be valued per player: who is the best
captain depends on which team players are still in and whom they face. `simulate_team` plays
whole tournaments and picks the captain per round the way we would in reality.
"""

import math
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from statistics import mean, quantiles

import yaml

from scoracle.sports.darts.tournament import KnockoutTournament, RoundProbabilities, TournamentPath

# round name -> category -> points for winning a match in that round
PointsTable = dict[str, dict[str, float]]


def load_points_scenarios(path: str | Path) -> dict[str, PointsTable]:
    """Read candidate points tables. Each scenario gives points per category for one round
    (`base`) and a factor per round; points = base * factor."""
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return {
        name: {
            rnd: {cat: base * factor for cat, base in scenario["base"].items()}
            for rnd, factor in scenario["round_factors"].items()
        }
        for name, scenario in raw["scenarios"].items()
    }


@dataclass(frozen=True)
class PlayerValue:
    player: str
    category: str
    expected_points: float


def expected_points(round_probs: dict[str, float], category: str, points: PointsTable) -> float:
    """Expected Scorito points for one player over the whole tournament (no captain)."""
    return sum(prob * points[rnd][category] for rnd, prob in round_probs.items())


def player_values(
    probs: RoundProbabilities, categories: dict[str, str], points: PointsTable
) -> list[PlayerValue]:
    """Expected points for every player who has a category, highest first."""
    values = [
        PlayerValue(
            player, categories[player], expected_points(probs[player], categories[player], points)
        )
        for player in probs
        if player in categories
    ]
    return sorted(values, key=lambda v: v.expected_points, reverse=True)


def pick_team(values: list[PlayerValue], players_per_category: dict[str, int]) -> list[PlayerValue]:
    """Best team: the top N players by expected points within each category."""
    team = []
    for category, needed in players_per_category.items():
        candidates = sorted(
            (v for v in values if v.category == category),
            key=lambda v: v.expected_points,
            reverse=True,
        )
        if len(candidates) < needed:
            raise ValueError(f"category {category} needs {needed} players, only {len(candidates)}")
        team.extend(candidates[:needed])
    return team


@dataclass(frozen=True)
class CaptainOption:
    player: str
    win_probability: float
    expected_captain_points: float


def captain_advice(
    team: list[PlayerValue],
    match_win_probability: dict[str, float],
    round_points: dict[str, float],
    multiplier: float,
) -> list[CaptainOption]:
    """Rank this round's captain options by expected points as captain.

    `match_win_probability` holds each still-active team player's chance to win their match
    in this round (from fresh match odds). Players not in it are out or not playing.
    """
    options = [
        CaptainOption(
            player=v.player,
            win_probability=match_win_probability[v.player],
            expected_captain_points=(
                match_win_probability[v.player] * round_points[v.category] * multiplier
            ),
        )
        for v in team
        if v.player in match_win_probability
    ]
    return sorted(options, key=lambda o: o.expected_captain_points, reverse=True)


@dataclass(frozen=True)
class TeamSimulation:
    """What a team scores over many simulated tournaments."""

    totals: list[float]  # team points per simulated tournament, captain included
    mean_base: float  # average points without any captain bonus
    mean_captain_bonus: dict[str, float]  # round -> average extra points from the captain
    captain_picks: dict[str, Counter[str]]  # round -> how often each player was captain

    @property
    def mean_total(self) -> float:
        return mean(self.totals)

    def percentile(self, pct: int) -> float:
        """Team total that `pct`% of simulated tournaments stay below (pct 1-99)."""
        return quantiles(self.totals, n=100)[pct - 1]

    def histogram(self, width: float) -> tuple[float, list[int]]:
        """The totals counted in bins of `width` points: (start of the first bin, counts).
        Bins start at a multiple of `width`, so the edges are round numbers."""
        start = math.floor(min(self.totals) / width) * width
        counts = [0] * (math.floor((max(self.totals) - start) / width) + 1)
        for total in self.totals:
            counts[math.floor((total - start) / width)] += 1
        return start, counts


def score_path(
    path: TournamentPath,
    tournament: KnockoutTournament,
    team: dict[str, str],
    points: PointsTable,
    captain_multiplier: dict[str, float],
    chosen: Mapping[str, str] | None = None,
) -> tuple[float, list[tuple[str, float] | None]]:
    """Team points in one played tournament: (points without captain, captain per round).

    Captain rule: before each round, take the team player with the highest expected points
    in that round (chance to beat the opponent they actually face x points for their
    category). The captain's extra points only count if they then win. For a round in
    `chosen` (round -> player, the captain I actually set) that player is the captain
    instead; if he is not in the team or no longer playing, the round has no captain.
    Per round the second value holds (captain, extra points earned), or None if no team
    player was left.
    """
    chosen = chosen or {}
    base = 0.0
    captains: list[tuple[str, float] | None] = []
    for r, played in enumerate(path):
        round_name = tournament.rounds[r].name
        round_points = points[round_name]
        extra_share = captain_multiplier[round_name] - 1.0
        if round_name in chosen:
            captain = chosen[round_name]
            extra = None
            for winner, loser in played:
                if winner in team:
                    base += round_points[team[winner]]
                if captain in team and captain in (winner, loser):
                    won = captain == winner
                    extra = extra_share * round_points[team[captain]] if won else 0.0
            captains.append((captain, extra) if extra is not None else None)
            continue
        best: tuple[float, str, float] | None = None  # (expected, player, extra if they win)
        for winner, loser in played:
            if winner in team:
                base += round_points[team[winner]]
            for player, opponent, won in ((winner, loser, True), (loser, winner, False)):
                if player not in team:
                    continue
                player_points = round_points[team[player]]
                expected = tournament.win_probability(player, opponent, r) * player_points
                if best is None or expected > best[0]:
                    best = (expected, player, extra_share * player_points if won else 0.0)
        captains.append((best[1], best[2]) if best else None)
    return base, captains


class TeamTally:
    """Adds up what one team scores, one simulated tournament at a time. Several tallies
    (different teams or points tables) can be fed from the same simulated tournaments."""

    def __init__(
        self,
        tournament: KnockoutTournament,
        team: dict[str, str],
        points: PointsTable,
        captain_multiplier: dict[str, float],
        chosen: Mapping[str, str] | None = None,
    ) -> None:
        self.tournament, self.team, self.points = tournament, team, points
        self.captain_multiplier = captain_multiplier
        self.chosen = chosen  # round -> the captain I actually set (see score_path)
        self.totals: list[float] = []
        self.base_sum = 0.0
        self.bonus = {rnd.name: 0.0 for rnd in tournament.rounds}
        self.picks: dict[str, Counter[str]] = {rnd.name: Counter() for rnd in tournament.rounds}

    def add(self, path: TournamentPath) -> None:
        base, captains = score_path(
            path, self.tournament, self.team, self.points, self.captain_multiplier, self.chosen
        )
        extra_total = 0.0
        for rnd, captain in zip(self.tournament.rounds, captains, strict=True):
            if captain is not None:
                self.picks[rnd.name][captain[0]] += 1
                self.bonus[rnd.name] += captain[1]
                extra_total += captain[1]
        self.base_sum += base
        self.totals.append(base + extra_total)

    def result(self) -> TeamSimulation:
        n = len(self.totals)
        return TeamSimulation(
            totals=self.totals,
            mean_base=self.base_sum / n,
            mean_captain_bonus={rnd: total / n for rnd, total in self.bonus.items()},
            captain_picks=self.picks,
        )


def simulate_team(
    tournament: KnockoutTournament,
    team: dict[str, str],
    points: PointsTable,
    captain_multiplier: dict[str, float],
    n_simulations: int = 10_000,
    seed: int | None = None,
    paths: Iterable[TournamentPath] | None = None,
    chosen: Mapping[str, str] | None = None,
) -> TeamSimulation:
    """Monte Carlo for a whole team (player -> category), captain choice included.

    Pass `paths` to score tournaments that were already simulated (e.g. to compare two
    teams on exactly the same simulated tournaments).
    """
    if paths is None:
        paths = tournament.simulate_paths(n_simulations, seed)
    tally = TeamTally(tournament, team, points, captain_multiplier, chosen)
    for path in paths:
        tally.add(path)
    return tally.result()


# --- choosing the team with the captain in mind -------------------------------------------


@dataclass(frozen=True)
class PathSummary:
    """One simulated tournament, reduced to what matters for a pool of candidate players."""

    base: dict[str, float]  # player -> points from their wins (no captain)
    # Per round, best captain option first: (expected points, player, extra points earned).
    options: list[list[tuple[float, str, float]]]


def summarise_path(
    path: TournamentPath,
    tournament: KnockoutTournament,
    pool: dict[str, str],
    points: PointsTable,
    captain_multiplier: dict[str, float],
) -> PathSummary:
    """Score every candidate in `pool` (player -> category) once, so that many different
    teams can afterwards be evaluated on the same tournament without replaying it."""
    base: dict[str, float] = {}
    options = []
    for r, played in enumerate(path):
        round_points = points[tournament.rounds[r].name]
        extra_share = captain_multiplier[tournament.rounds[r].name] - 1.0
        in_round = []
        for winner, loser in played:
            if winner in pool:
                base[winner] = base.get(winner, 0.0) + round_points[pool[winner]]
            for player, opponent, won in ((winner, loser, True), (loser, winner, False)):
                if player in pool:
                    player_points = round_points[pool[player]]
                    expected = tournament.win_probability(player, opponent, r) * player_points
                    in_round.append((expected, player, extra_share * player_points if won else 0.0))
        in_round.sort(key=lambda option: -option[0])
        options.append(in_round)
    return PathSummary(base, options)


def team_total(summary: PathSummary, team: set[str] | dict[str, str]) -> float:
    """Team points in one summarised tournament, captain included (same rule as
    `score_path`: per round, the team player with the highest expected points)."""
    total = sum(summary.base.get(player, 0.0) for player in team)
    for in_round in summary.options:
        for _, player, extra in in_round:
            if player in team:
                total += extra
                break
    return total


def mean_team_total(summaries: list[PathSummary], team: set[str] | dict[str, str]) -> float:
    return sum(team_total(summary, team) for summary in summaries) / len(summaries)


def improve_team(
    summaries: list[PathSummary], team: dict[str, str], pool: dict[str, str]
) -> dict[str, str]:
    """Hill climbing: keep making the single best swap (a team player for a candidate of
    the same category) while it raises the average team total, captain included.

    Picking by expected points alone ignores the captain. Since only one player per round
    can be captain, a second or third strong captain option for the same round is worth less
    than its own numbers suggest, and a player who covers a round where the team has no good
    captain is worth more. Swapping on simulated totals takes that into account.
    """
    current = dict(team)
    best_score = mean_team_total(summaries, current)
    while True:
        best_swap: tuple[str, str] | None = None
        for leaving, category in current.items():
            for candidate, candidate_category in pool.items():
                if candidate in current or candidate_category != category:
                    continue
                trial = (current.keys() - {leaving}) | {candidate}
                score = mean_team_total(summaries, trial)
                if score > best_score:
                    best_score, best_swap = score, (leaving, candidate)
        if best_swap is None:
            return current
        leaving, candidate = best_swap
        category = current.pop(leaving)
        current[candidate] = category
