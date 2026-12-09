from datetime import date, timedelta

from scoracle.core.db import connect
from scoracle.sources.dartsapi import save_results
from scoracle.sports.darts.elo import EloConfig
from scoracle.sports.darts.ranking import current_ranking


def result(n: int, winner: str, loser: str) -> dict:
    return {
        "match_id": f"mt_{n}",
        # 8 days apart, so identical results aren't treated as duplicate records
        "played_on": str(date(2026, 1, 1) + timedelta(days=8 * n)),
        "round": "final",
        "winner": {"player_id": winner, "name": winner.upper(), "score": 6},
        "loser": {"player_id": loser, "name": loser.upper(), "score": 3},
        "event": {"event_id": f"ev_{n}", "competition_id": "cp_x", "tier": "european_tour"},
    }


def test_ranking_orders_established_players_by_elo() -> None:
    con = connect(":memory:")
    save_results(con, [result(n, "a", "b") for n in range(1, 11)])
    ranking = current_ranking(con, on=date(2026, 4, 1), min_matches=5, config=EloConfig())
    assert [p.name for p in ranking] == ["A", "B"]
    assert ranking[0].wins == 10 and ranking[1].losses == 10


def test_players_with_too_few_matches_are_left_out() -> None:
    con = connect(":memory:")
    save_results(con, [result(1, "a", "b")])
    assert current_ranking(con, on=date(2026, 2, 1), min_matches=5) == []
