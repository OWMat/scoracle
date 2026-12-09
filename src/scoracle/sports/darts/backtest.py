"""The darts match data as the model sees it: loading, cleaning and format checks.

Duplicates are removed, separate player pools are left out and matches come in a fixed
order, so every run of the model sees exactly the same history. (The old one-tournament
backtest lived here too; the walk-forward evaluation in `walkforward.py` replaced it.)
"""

from datetime import date

import duckdb

from scoracle.sports.darts.elo import (
    WORLD_CHAMPIONSHIP_ID,
    Match,
)

# DartsAPI round name -> sets needed to win, World Championship format
WORLD_CHAMPIONSHIP_SETS = {
    "last_128": 3,
    "last_96": 3,
    "last_64": 3,
    "last_32": 4,
    "last_16": 4,
    "quarter_final": 5,
    "semi_final": 6,
    "final": 7,
}

# Competitions played in sets: their scores are sets, not legs, so they're left out when
# learning the Elo-to-leg conversion.
SET_FORMAT_COMPETITIONS = frozenset(
    {WORLD_CHAMPIONSHIP_ID, "cp_7B1KJZ"}  # World Championship, World Grand Prix
)


# Separate player pools that rarely meet the main tour. Winning inside such a pool inflates
# Elo without saying much about strength against tour players (experiment 001).
EXCLUDED_TIERS = frozenset({"womens_series"})


# DartsAPI stores some events twice: once per day ("Czech Darts Open, 5 Sep") and once as a
# whole ("European Tour", every match dated on the final day). A match counts as a copy of
# another if the same players met in the same round with the same winner and score within
# 7 days; only the earliest copy is kept. The raw table is left untouched.
DUPLICATE_WINDOW_DAYS = 7

# The model's data window starts here (model v1.3.1). Older data in the database is ignored
# unless asked for, so adding history never silently changes the frozen model.
HISTORY_FROM = date(2024, 11, 1)


def clean_matches_sql(since: date | None = None) -> str:
    """SQL for the cleaned results table. The date limit is applied *before* removing
    duplicates, so a match is never dropped because its copy falls outside the window."""
    source = (
        f"(SELECT * FROM darts_results WHERE played_on >= DATE '{since.isoformat()}')"
        if since
        else "darts_results"
    )
    return f"""
    SELECT x.* FROM {source} x
    WHERE NOT EXISTS (
        SELECT 1 FROM {source} y
        WHERE y.winner_id = x.winner_id AND y.loser_id = x.loser_id
          AND y.winner_score = x.winner_score AND y.loser_score = x.loser_score
          AND y.round IS NOT DISTINCT FROM x.round
          AND abs(y.played_on - x.played_on) <= {DUPLICATE_WINDOW_DAYS}
          AND (y.played_on < x.played_on
               OR (y.played_on = x.played_on AND y.match_id < x.match_id)))
"""


CLEAN_MATCHES_SQL = clean_matches_sql()  # whole table, used by the data audit


def load_matches(
    con: duckdb.DuckDBPyConnection,
    excluded_tiers: frozenset[str] = EXCLUDED_TIERS,
    since: date | None = HISTORY_FROM,
) -> list[Match]:
    """Cleaned matches from `since` on: duplicates removed, separate pools excluded, in date
    order. Pass `since=None` for everything in the database."""
    rows = con.execute(
        f"""SELECT played_on, winner_id, loser_id, winner_score, loser_score, tier,
                   competition_id, round
            FROM ({clean_matches_sql(since)})
            WHERE tier IS NULL OR NOT list_contains(?, tier)
            ORDER BY played_on, match_id""",  # fixed tie order: reproducible runs
        [list(excluded_tiers)],
    ).fetchall()
    return [Match(*row) for row in rows]


def is_leg_format(match: Match) -> bool:
    """Usable for learning the leg conversion: a normal leg-format score."""
    return (
        match.competition_id not in SET_FORMAT_COMPETITIONS
        and match.winner_score is not None
        and match.loser_score is not None
        and 2 <= match.winner_score <= 20
        and 0 <= match.loser_score < match.winner_score
    )
