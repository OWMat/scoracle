from datetime import date

from scoracle.core.db import connect
from scoracle.sources.dartsapi import (
    ingest_pdc_results,
    result_to_row,
    save_order_of_merit,
    save_results,
)
from scoracle.sports.darts.backtest import load_matches

RESULT = {
    "match_id": "mt_1",
    "played_on": "2026-01-03",
    "round": "final",
    "winner": {"player_id": "pl_A", "name": "Luke Littler", "score": 7},
    "loser": {"player_id": "pl_B", "name": "Gian van Veen", "score": 1},
    "record": "archive",
    "result_status": "final",
    "event": {
        "event_id": "ev_1",
        "competition_id": "cp_P0X9NS",
        "name": "World Championship",
        "tier": "tour_other",
    },
}


def test_result_maps_to_row() -> None:
    row = result_to_row(RESULT)
    assert row[0] == "mt_1"
    assert row[3:6] == ("pl_A", "Luke Littler", 7)
    assert row[11] == "cp_P0X9NS"


def test_saving_twice_does_not_duplicate() -> None:
    con = connect(":memory:")
    save_results(con, [RESULT])
    save_results(con, [RESULT])
    assert con.execute("SELECT count(*) FROM darts_results").fetchone()[0] == 1


class FakeClient:
    """Returns one competition and, on every call, the results it holds at that moment."""

    def __init__(self) -> None:
        self.results: list[dict] = []
        self.calls_made = 0

    def paginate(self, path: str, params: dict) -> list[dict]:
        self.calls_made += 1
        if path == "/competitions":
            return [{"competition_id": "cp_P0X9NS", "name": "World Championship"}]
        return list(self.results)


def test_a_download_ending_in_the_last_week_is_fetched_again() -> None:
    con, client = connect(":memory:"), FakeClient()
    window = ("2026-11-02", "2026-11-30")
    # 3 December: the days after 26 November are not available yet.
    ingest_pdc_results(con, client, *window, today=date(2026, 12, 3))
    client.results = [RESULT]
    # The same command a week later fetches again, and then counts as finished.
    assert ingest_pdc_results(con, client, *window, today=date(2026, 12, 9)) == 1
    calls = client.calls_made
    ingest_pdc_results(con, client, *window, today=date(2026, 12, 10))
    assert client.calls_made == calls + 1  # only the list of competitions
    assert con.execute("SELECT count(*) FROM darts_results").fetchone()[0] == 1


def test_saving_no_results_is_fine() -> None:
    assert save_results(connect(":memory:"), []) == 0


def test_order_of_merit_saved() -> None:
    con = connect(":memory:")
    oom = {
        "date": "2026-11-09",
        "table": [{"position": 1, "player_id": "pl_A", "name": "Luke Littler"}],
    }
    assert save_order_of_merit(con, oom) == 1
    name = con.execute("SELECT player_name FROM darts_rankings").fetchone()[0]
    assert name == "Luke Littler"


def test_load_matches_drops_copies_of_the_same_match() -> None:
    con = connect(":memory:")
    copy = {
        **RESULT,
        "match_id": "mt_2",
        "played_on": "2026-01-05",  # same match, stored again under a later date
        "event": {**RESULT["event"], "event_id": "ev_2"},
    }
    rematch = {
        **copy,
        "match_id": "mt_3",
        "winner": {**RESULT["winner"], "score": 7},
        "loser": {**RESULT["loser"], "score": 5},
    }  # different score: a real rematch
    save_results(con, [RESULT, copy, rematch])
    matches = load_matches(con)
    assert len(matches) == 2
    assert str(matches[0].played_on) == "2026-01-03"  # the earliest copy is kept


def test_history_window_applies_before_removing_duplicates() -> None:
    con = connect(":memory:")
    old_copy = {**RESULT, "match_id": "mt_old", "played_on": "2025-12-30"}
    current = {**RESULT, "match_id": "mt_new", "played_on": "2026-01-03"}
    save_results(con, [old_copy, current])
    # Without a window the older copy wins; with the window the current match must survive.
    assert [str(m.played_on) for m in load_matches(con, since=None)] == ["2025-12-30"]
    assert [str(m.played_on) for m in load_matches(con, since=date(2026, 1, 1))] == ["2026-01-03"]
