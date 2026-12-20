"""Building blocks that connect ratings, the bracket and the Scorito game for one darts event.

The forecast script (`scripts/darts/darts_forecast.py`) puts them in order:

    state file + database -> field and draw -> match model (Elo, recalibration, odds)
    -> tournament (with results so far) -> points per player -> team and captain

Everything that is still a guess (the draw, categories, points table) comes from the event's
`tournament/assumptions.yaml` and is replaced by the real thing as soon as the state file or
the rules file has it.
"""

import random
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import duckdb
import yaml

from scoracle.games.darts_manager import PointsTable, load_points_scenarios
from scoracle.games.rules import GameRules, Status
from scoracle.sports.darts.draw import replace_player, seeded_draw
from scoracle.sports.darts.elo import WORLD_CHAMPIONSHIP_ID, Match
from scoracle.sports.darts.forecast import LiveElo, MarketPrice, MatchupModel
from scoracle.sports.darts.match import MatchFormat
from scoracle.sports.darts.state import TournamentState
from scoracle.sports.darts.tournament import KnockoutTournament, MatchModel, Result, Round

# Our round names -> DartsAPI round names, so hand-entered results look like downloaded ones.
DARTSAPI_ROUND = {
    "R1": "last_128",
    "R2": "last_64",
    "R3": "last_32",
    "R4": "last_16",
    "QF": "quarter_final",
    "SF": "semi_final",
    "F": "final",
}
FIELD_SIZE = 128
SEEDS = 32


@dataclass(frozen=True)
class Assumptions:
    """Stand-ins for Scorito rules that aren't published yet."""

    players_per_category: dict[str, int]
    category_by_rank: dict[str, tuple[int, int]]  # category -> first and last rank in the field
    baseline: str  # the scenario the proposed team is based on
    scenarios: dict[str, PointsTable]
    descriptions: dict[str, str]


def load_assumptions(path: str | Path) -> Assumptions:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return Assumptions(
        players_per_category=raw["players_per_category"],
        category_by_rank={cat: tuple(band) for cat, band in raw["category_by_rank"].items()},
        baseline=raw["baseline"],
        scenarios=load_points_scenarios(path),
        descriptions={name: s["description"] for name, s in raw["scenarios"].items()},
    )


# Letters that Unicode treats as letters of their own rather than accented ones, so NFKD
# leaves them alone ('Białecki' would not match 'Bialecki'). Applied after casefold.
_UNACCENTED = str.maketrans(
    {"ł": "l", "ø": "o", "đ": "d", "ð": "d", "ı": "i", "æ": "ae", "œ": "oe"}
)


def name_key(name: str) -> str:
    """A name reduced to what should match across sources: no accents, capitals or
    punctuation. 'Karel Sedláček' and 'karel sedlacek' give the same key, and so do
    'Sebastian Białecki' and 'Sebastian Bialecki'."""
    plain = unicodedata.normalize("NFKD", name)
    letters = "".join(c for c in plain if c.isalnum() or c.isspace())
    return " ".join(letters.casefold().translate(_UNACCENTED).split())


class PlayerDirectory:
    """Player names <-> database ids. The state file uses names; the models use ids."""

    def __init__(
        self, con: duckdb.DuckDBPyConnection, aliases: dict[str, str] | None = None
    ) -> None:
        """`aliases` maps another spelling to the database's ({David Cameron: Dave
        Cameron}). The other spelling is kept as the player's name, so the draw, results
        and odds that use it keep matching."""
        rows = con.execute(
            """
            WITH appearances AS (
                SELECT winner_id AS player_id, winner_name AS name FROM darts_results
                UNION ALL
                SELECT loser_id, loser_name FROM darts_results
                UNION ALL
                SELECT player_id, player_name FROM darts_rankings
            )
            SELECT player_id, name, count(*) AS n
            FROM appearances
            WHERE name IS NOT NULL
            GROUP BY player_id, name
            ORDER BY n
            """
        ).fetchall()
        # Ordered by number of appearances, so the most common spelling and player win.
        self.names = {player_id: name for player_id, name, _ in rows}
        self._ids = {name_key(name): player_id for player_id, name, _ in rows}
        self.unknown: set[str] = set()
        for spelling, database_name in (aliases or {}).items():
            player_id = self._ids.get(name_key(database_name))
            if player_id is None:
                raise ValueError(f"Alias '{spelling}': no player '{database_name}' in the data")
            self._ids[name_key(spelling)] = player_id
            self.names[player_id] = spelling.strip()

    def id_of(self, name: str) -> str:
        """Database id for a name. A player we have no data on (e.g. a new qualifier) gets
        a made-up id and is remembered in `unknown`, so the report can list them."""
        player_id = self._ids.get(name_key(name))
        if player_id is None:
            self.unknown.add(name.strip())
            player_id = f"new:{name_key(name)}"
            self.names.setdefault(player_id, name.strip())
        return player_id

    def matching(self, fragment: str, players: Sequence[str]) -> list[str]:
        """Players (ids) among `players` whose name contains every word of `fragment`:
        'littler' or 'van veen' is enough to find one player in a match."""
        words = name_key(fragment).split()
        return [p for p in players if all(w in name_key(self.name_of(p)).split() for w in words)]

    def name_of(self, player_id: str) -> str:
        return self.names.get(player_id, player_id)


def world_ranking(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Latest Order of Merit: player id -> position."""
    return dict(
        con.execute(
            """SELECT player_id, position FROM darts_rankings
               WHERE ranking_date = (SELECT max(ranking_date) FROM darts_rankings)"""
        ).fetchall()
    )


def placeholder_draw(world_rank: dict[str, int], rng: random.Random) -> list[str]:
    """A stand-in draw: the top 128 of the Order of Merit, top 32 seeded, rest random."""
    field = sorted(world_rank, key=world_rank.get)[:FIELD_SIZE]
    if len(field) < FIELD_SIZE:
        raise ValueError(f"the ranking has only {len(field)} players, need {FIELD_SIZE}")
    return seeded_draw(field[:SEEDS], field[SEEDS:], rng)


def real_draw(state: TournamentState, directory: PlayerDirectory) -> list[str] | None:
    """The draw from the state file as ids, with withdrawals applied (None if not drawn)."""
    if state.draw is None:
        return None
    draw = [directory.id_of(name) for name in state.draw]
    for change in state.replacements:
        draw = replace_player(
            draw, directory.id_of(change.out), directory.id_of(change.replaced_by)
        )
    return draw


def categories_by_rank(
    draw: Sequence[str], world_rank: dict[str, int], bands: dict[str, tuple[int, int]]
) -> dict[str, str]:
    """Stand-in categories: order the field by Order of Merit position (unranked players
    last) and cut it into the assumed bands."""
    ordered = sorted(draw, key=lambda p: world_rank.get(p, 10_000))
    categories = {}
    for index, player in enumerate(ordered, 1):
        for category, (first, last) in bands.items():
            if first <= index <= last:
                categories[player] = category
    return categories


def rounds_from_rules(rules: GameRules) -> list[Round]:
    sets_to_win = rules.get("sets_to_win")
    return [Round(name, MatchFormat(sets_to_win=sets_to_win[name])) for name in rules.get("rounds")]


def points_tables(rules: GameRules, assumptions: Assumptions) -> tuple[dict[str, PointsTable], str]:
    """Points tables to use, and which one the team is built on.

    Once the rules file has the real table, that is the only one. Until then: the scenarios.
    """
    if rules.facts["points_per_round"].status is not Status.UNKNOWN:
        return {"scorito": rules.get("points_per_round")}, "scorito"
    return assumptions.scenarios, assumptions.baseline


def bracket_results(state: TournamentState, directory: PlayerDirectory) -> list[Result]:
    return [
        Result(m.round, directory.id_of(m.winner), directory.id_of(m.loser)) for m in state.results
    ]


def results_for_elo(
    state: TournamentState, directory: PlayerDirectory, known: Sequence[Match]
) -> list[Match]:
    """Hand-entered results as Elo matches, so ratings keep up during the tournament.

    Walkovers are skipped (nothing was played), and so is any match the database already
    has: the download lags a week behind, and nothing may count twice.
    """
    already = {
        (m.winner, m.loser, m.round)
        for m in known
        if m.competition_id == WORLD_CHAMPIONSHIP_ID and m.played_on >= state.tournament_start
    }
    matches = []
    for played in state.results:
        winner, loser = directory.id_of(played.winner), directory.id_of(played.loser)
        api_round = DARTSAPI_ROUND[played.round]
        if played.walkover or (winner, loser, api_round) in already:
            continue
        sets = played.sets or (None, None)
        matches.append(
            Match(
                played_on=played.played_on or state.tournament_start,
                winner=winner,
                loser=loser,
                winner_score=sets[0],
                loser_score=sets[1],
                tier="majors",
                competition_id=WORLD_CHAMPIONSHIP_ID,
                round=api_round,
            )
        )
    return matches


def apply_market(
    model: MatchupModel,
    market: dict[str, list[tuple[str, str, float]]],
    rounds: Sequence[Round],
    directory: PlayerDirectory,
    market_weight: float,
) -> MatchupModel:
    """Blend bookmaker prices into the model, round by round in playing order, so a later
    round's odds are compared with strengths that already include the earlier rounds."""
    for rnd in rounds:
        prices = [
            MarketPrice(directory.id_of(a), directory.id_of(b), p_a, rnd.format)
            for a, b, p_a in market.get(rnd.name, [])
        ]
        if prices:
            model = model.with_market(prices, market_weight)
    return model


class LiveEloWithout(LiveElo):
    """Live ratings for a what-if: `player` loses the match they play in `round_index`."""

    def __init__(self, player: str, round_index: int, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.player, self.round_index = player, round_index

    def probability(self, a: str, b: str, round_index: int) -> float:
        if round_index == self.round_index and self.player in (a, b):
            return 0.0 if a == self.player else 1.0
        return super().probability(a, b, round_index)


def build_tournament(
    draw: list[str],
    model: MatchupModel,
    rounds: list[Round],
    results: Sequence[Result] = (),
    knocked_out: str | None = None,
    live: bool = False,
) -> KnockoutTournament:
    """The bracket with the forecast model plugged in.

    `knocked_out` is for what-if questions: that player loses their next match.
    `live` lets ratings move during each simulated tournament (experiment 014); the exact
    calculation is unaffected and keeps using the ratings as they are now.
    """

    def match_model(a: str, b: str, round_index: int) -> float:
        return model.match_probability(a, b, rounds[round_index].format)

    chosen: MatchModel = match_model
    formats = [rnd.format for rnd in rounds]
    live_ratings = LiveElo(model, formats) if live else None
    if knocked_out is not None:
        wins = sum(1 for res in results if res.winner == knocked_out)

        def without_player(a: str, b: str, round_index: int) -> float:
            if round_index == wins and knocked_out in (a, b):
                return 0.0 if a == knocked_out else 1.0
            return match_model(a, b, round_index)

        chosen = without_player
        if live:
            live_ratings = LiveEloWithout(knocked_out, wins, model, formats)
    return KnockoutTournament(
        draw, None, rounds, match_model=chosen, results=results, live=live_ratings
    )


def bracket_only(
    draw: list[str], rounds: list[Round], results: Sequence[Result] = ()
) -> KnockoutTournament:
    """The bracket without any forecast: enough to check results against the draw and to
    list which matches are still to be played."""
    return KnockoutTournament(draw, None, rounds, match_model=lambda a, b, r: 0.5, results=results)
