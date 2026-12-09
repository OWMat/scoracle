"""DartsAPI adapter (https://dartsapi.com): results and the PDC Order of Merit.

Free key: 60 calls/minute, 500/day, results at least 7 days old. Downloads are logged in
`ingest_log` so a run that hits the daily limit can simply be started again later.
"""

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterator
from datetime import date, timedelta
from typing import Any

import duckdb

from scoracle.core.config import require_env

SOURCE = "dartsapi"
BASE_URL = "https://api.dartsapi.com/v1"
USER_AGENT = "Scoracle/0.1 (hobby forecasting project)"
PAGE_SIZE = 200  # maximum allowed by /results
SECONDS_BETWEEN_CALLS = 1.1  # stay under 60 calls per minute
PDC_ORGANISER = "pdc"
# The free key returns results that are at least this many days old. A download whose last
# day is more recent may be incomplete, so it is not recorded as finished.
RESULTS_DELAY_DAYS = 7


class DailyLimitReached(Exception):
    """The daily allowance is used up; run again after midnight UTC."""


class DartsApiClient:
    def __init__(self, api_key: str | None = None) -> None:
        self._api_key = api_key or require_env("DARTSAPI_API_KEY")
        self._last_call = 0.0
        self.calls_made = 0

    def get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """GET one endpoint, respecting the rate limit. Returns the {data, meta} envelope."""
        wait = SECONDS_BETWEEN_CALLS - (time.monotonic() - self._last_call)
        if wait > 0:
            time.sleep(wait)
        query = urllib.parse.urlencode({k: v for k, v in (params or {}).items() if v is not None})
        request = urllib.request.Request(
            f"{BASE_URL}{path}?{query}",
            headers={"Authorization": f"Bearer {self._api_key}", "User-Agent": USER_AGENT},
        )
        self._last_call = time.monotonic()
        self.calls_made += 1
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            body = error.read().decode("utf-8", errors="replace")
            if error.code == 429 and "allowance_used" in body:
                raise DailyLimitReached(body) from error
            raise

    def paginate(self, path: str, params: dict[str, Any]) -> Iterator[dict[str, Any]]:
        """Yield every item of a list endpoint, following the cursor."""
        cursor = None
        while True:
            page = self.get(path, {**params, "cursor": cursor})
            yield from page["data"]
            cursor = page["meta"].get("next_cursor")
            if not cursor:
                return


def result_to_row(item: dict[str, Any]) -> tuple:
    """Map a DartsAPI result item onto a darts_results row."""
    event = item.get("event") or {}
    winner, loser = item["winner"], item["loser"]
    return (
        item["match_id"],
        item["played_on"],
        item.get("round"),
        winner["player_id"],
        winner.get("name"),
        winner.get("score"),
        loser["player_id"],
        loser.get("name"),
        loser.get("score"),
        event.get("event_id"),
        event.get("name"),
        event.get("competition_id"),
        event.get("tier"),
        SOURCE,
    )


def save_results(con: duckdb.DuckDBPyConnection, items: list[dict[str, Any]]) -> int:
    rows = [result_to_row(item) for item in items]
    if not rows:  # DuckDB's executemany rejects an empty list
        return 0
    con.executemany(
        """INSERT OR REPLACE INTO darts_results
           (match_id, played_on, round, winner_id, winner_name, winner_score, loser_id,
            loser_name, loser_score, event_id, event_name, competition_id, tier, source)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        rows,
    )
    return len(rows)


def save_order_of_merit(con: duckdb.DuckDBPyConnection, oom: dict[str, Any]) -> int:
    rows = [
        (
            oom["date"],
            entry["position"],
            entry["player_id"],
            entry.get("name"),
            entry.get("country_code"),
            entry.get("prize_money_gbp"),
            SOURCE,
        )
        for entry in oom["table"]
    ]
    con.executemany("INSERT OR REPLACE INTO darts_rankings VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
    return len(rows)


def _already_done(con: duckdb.DuckDBPyConnection, task: str) -> bool:
    found = con.execute(
        "SELECT 1 FROM ingest_log WHERE source = ? AND task = ?", [SOURCE, task]
    ).fetchone()
    return found is not None


def _mark_done(con: duckdb.DuckDBPyConnection, task: str, rows: int) -> None:
    con.execute(
        "INSERT OR REPLACE INTO ingest_log (source, task, rows) VALUES (?, ?, ?)",
        [SOURCE, task, rows],
    )


def window_is_complete(date_to: str, today: date) -> bool:
    """True if every day up to `date_to` is old enough for the free key to return it."""
    return date.fromisoformat(date_to) < today - timedelta(days=RESULTS_DELAY_DAYS)


def ingest_pdc_results(
    con: duckdb.DuckDBPyConnection,
    client: DartsApiClient,
    date_from: str,
    date_to: str,
    today: date | None = None,
) -> int:
    """Download results of every PDC competition between two dates. Resumable: a finished
    download is skipped next time, unless its last days were too recent to be complete."""
    complete = window_is_complete(date_to, today or date.today())
    if not complete:
        print(
            f"  {date_to} is less than {RESULTS_DELAY_DAYS + 1} days ago: the last days may be "
            "missing, so this download is not recorded as finished. Run it again later."
        )
    competitions = list(
        client.paginate("/competitions", {"organiser": PDC_ORGANISER, "limit": 200})
    )
    total = 0
    for competition in competitions:
        task = f"results:{competition['competition_id']}:{date_from}:{date_to}"
        if _already_done(con, task):
            continue
        items = list(
            client.paginate(
                "/results",
                {
                    "competition_id": competition["competition_id"],
                    "from": date_from,
                    "to": date_to,
                    "limit": PAGE_SIZE,
                },
            )
        )
        saved = save_results(con, items)
        if complete:
            _mark_done(con, task, saved)
        total += saved
        print(f"  {competition['name']:<55} {saved:>5} matches  (calls: {client.calls_made})")
    return total


def ingest_order_of_merit(con: duckdb.DuckDBPyConnection, client: DartsApiClient) -> int:
    return save_order_of_merit(con, client.get("/order-of-merit")["data"])
