"""The current Elo ranking, for people to read."""

from dataclasses import dataclass
from datetime import date

import duckdb

from scoracle.sports.darts.backtest import load_matches
from scoracle.sports.darts.elo import EloConfig, run_elo


@dataclass(frozen=True)
class RankedPlayer:
    rank: int
    player_id: str
    name: str
    elo: float
    world_rank: int | None
    wins: int
    losses: int
    last_match: date


def current_ranking(
    con: duckdb.DuckDBPyConnection,
    on: date,
    min_matches: int = 30,
    config: EloConfig | None = None,
) -> list[RankedPlayer]:
    """Players with at least `min_matches` matches, ordered by Elo on the given day
    (including inactivity decay). Fewer matches means too little evidence to rank."""
    matches = load_matches(con)
    elo, _ = run_elo(matches, config)
    names = dict(
        con.execute(
            "SELECT winner_id, winner_name FROM darts_results "
            "UNION SELECT loser_id, loser_name FROM darts_results"
        ).fetchall()
    )
    world = dict(
        con.execute(
            """SELECT player_id, position FROM darts_rankings
               WHERE ranking_date = (SELECT max(ranking_date) FROM darts_rankings)"""
        ).fetchall()
    )
    wins: dict[str, int] = {}
    for m in matches:
        wins[m.winner] = wins.get(m.winner, 0) + 1
    established = [p for p, n in elo.matches_played.items() if n >= min_matches]
    established.sort(key=lambda p: -elo.rating(p, on=on))
    return [
        RankedPlayer(
            rank=i,
            player_id=p,
            name=names.get(p, p),
            elo=elo.rating(p, on=on),
            world_rank=world.get(p),
            wins=wins.get(p, 0),
            losses=elo.matches_played[p] - wins.get(p, 0),
            last_match=elo.last_played[p],
        )
        for i, p in enumerate(established, 1)
    ]
