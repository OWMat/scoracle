"""The tournament state file: everything a human enters by hand during the event.

One YAML file per event (`events/<event>/tournament/state.yaml`) holds the draw, withdrawals
and our own Scorito team. The forecast script reads it on every run.

Results live next to it in `results.csv`, written by `scripts/darts/fetch_darts_results.py`
and `scripts/darts/darts_result.py`; `load_state` adds them to the state.

Bookmaker odds live next to it in `odds.csv`: one row per bookmaker price, never overwritten,
so every snapshot stays available for the review afterwards.
"""

import csv
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

from scoracle.sports.darts.odds import consensus, implied_probability


class PlayedMatch(BaseModel):
    """One finished match. `score` is in sets, winner first, e.g. "3-1"."""

    model_config = ConfigDict(extra="forbid")

    round: str
    winner: str
    loser: str
    score: str | None = None
    played_on: date | None = None
    walkover: bool = False  # opponent withdrew: counts in the bracket, not for the Elo

    @field_validator("score")
    @classmethod
    def score_is_winner_first(cls, value: str | None) -> str | None:
        if value is None:
            return value
        won, lost = (int(part) for part in value.split("-"))
        if won <= lost:
            raise ValueError(f"score must be winner first, e.g. '3-1', got '{value}'")
        return value

    @property
    def sets(self) -> tuple[int, int] | None:
        if self.score is None:
            return None
        won, lost = self.score.split("-")
        return int(won), int(lost)


class Replacement(BaseModel):
    """A withdrawal before the tournament: `replaced_by` takes over the bracket slot."""

    model_config = ConfigDict(extra="forbid")

    out: str
    replaced_by: str


class ScoritoStanding(BaseModel):
    """What Scorito shows for my team after a round. Typed over by hand; only shown on the
    website, the forecast does not use it."""

    model_config = ConfigDict(extra="forbid")

    points_total: float | None = None  # my total after the round
    place: int | None = None  # my place in the general ranking
    teams: int | None = None  # the number of teams in that ranking


class TournamentState(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tournament_start: date
    # 128 player names in bracket order (1 plays 2, 3 plays 4, ...). None = not drawn yet.
    draw: list[str] | None = None
    # player name -> Scorito category. None = not published yet.
    categories: dict[str, str] | None = None
    replacements: list[Replacement] = Field(default_factory=list)
    # Other spellings of a player in our database, e.g. {David Cameron: Dave Cameron}: the
    # draw, results and odds keep the source's name and get the database player's rating.
    aliases: dict[str, str] = Field(default_factory=dict)
    results: list[PlayedMatch] = Field(default_factory=list)
    # Our entered Scorito team. None = not entered yet: the script proposes one.
    my_team: list[str] | None = None
    # The captain we actually chose per round, e.g. {R1: Luke Littler}. The simulated team
    # totals use it for those rounds instead of the captain rule; the captain advice for the
    # next round doesn't depend on it.
    captains: dict[str, str] = Field(default_factory=dict)
    # Scorito's own numbers after each round, e.g. {R1: {points_total: 310, place: 9400,
    # teams: 46200}}.
    scorito: dict[str, ScoritoStanding] = Field(default_factory=dict)
    # Weight of bookmaker odds against the model, on the log-odds scale (a judgement call:
    # model card, "What is not part of the model").
    market_weight: float = Field(default=0.7, ge=0.0, le=1.0)


RESULT_COLUMNS = ["round", "winner", "loser", "score", "played_on", "walkover"]


def results_file(state_path: str | Path) -> Path:
    """Results entered with `scripts/darts/darts_result.py` live next to the state file."""
    return Path(state_path).with_name("results.csv")


def load_results(path: str | Path) -> list[PlayedMatch]:
    path = Path(path)
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return [
            PlayedMatch(
                round=row["round"],
                winner=row["winner"],
                loser=row["loser"],
                score=row["score"] or None,
                played_on=row["played_on"] or None,
                walkover=row["walkover"] == "1",
            )
            for row in csv.DictReader(handle)
        ]


def append_results(path: str | Path, matches: list[PlayedMatch]) -> None:
    path = Path(path)
    is_new = not path.exists()
    with path.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        if is_new:
            writer.writerow(RESULT_COLUMNS)
        for m in matches:
            writer.writerow(
                [m.round, m.winner, m.loser, m.score or "", m.played_on or "", int(m.walkover)]
            )


def load_state(path: str | Path) -> TournamentState:
    """The state file, plus any results in `results.csv` in the same folder."""
    state = TournamentState(**yaml.safe_load(Path(path).read_text(encoding="utf-8")))
    state.results.extend(load_results(results_file(path)))
    return state


ODDS_COLUMNS = ["taken_at", "round", "player_a", "player_b", "bookmaker", "odds_a", "odds_b"]


def load_market(path: str | Path) -> dict[str, list[tuple[str, str, float]]]:
    """Market view per round from the odds file: round -> [(player_a, player_b, P(a wins))].

    Per match and bookmaker only the most recent price counts; bookmakers are then combined
    by their median. Returns {} if there is no odds file yet.
    """
    path = Path(path)
    if not path.exists():
        return {}
    latest: dict[tuple[str, frozenset[str], str], tuple[datetime, str, float]] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            taken_at = datetime.fromisoformat(row["taken_at"])
            pair = frozenset((row["player_a"], row["player_b"]))
            key = (row["round"], pair, row["bookmaker"])
            if key not in latest or taken_at > latest[key][0]:
                p_a = implied_probability(float(row["odds_a"]), float(row["odds_b"]))
                latest[key] = (taken_at, row["player_a"], p_a)
    per_match: dict[tuple[str, frozenset[str]], dict[str, list[float]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for (rnd, pair, _), (_, player_a, p_a) in latest.items():
        other = next(iter(pair - {player_a}))
        per_match[(rnd, pair)][player_a].append(p_a)
        per_match[(rnd, pair)][other].append(1.0 - p_a)
    market: dict[str, list[tuple[str, str, float]]] = defaultdict(list)
    for (rnd, pair), by_player in per_match.items():
        player_a, player_b = sorted(pair)
        market[rnd].append((player_a, player_b, consensus(by_player[player_a])))
    return dict(market)
