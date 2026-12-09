"""Local DuckDB database: every data source writes here, the models read from here.

The database file lives in data/ and is gitignored, so downloaded data stays on this machine.
"""

from pathlib import Path

import duckdb

from scoracle.core.config import DATABASE_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS darts_results (
    match_id       VARCHAR PRIMARY KEY,
    played_on      DATE NOT NULL,
    round          VARCHAR,
    winner_id      VARCHAR NOT NULL,
    winner_name    VARCHAR,
    winner_score   INTEGER,
    loser_id       VARCHAR NOT NULL,
    loser_name     VARCHAR,
    loser_score    INTEGER,
    event_id       VARCHAR,
    event_name     VARCHAR,
    competition_id VARCHAR,
    tier           VARCHAR,
    source         VARCHAR NOT NULL,
    fetched_at     TIMESTAMP DEFAULT current_timestamp
);

CREATE TABLE IF NOT EXISTS darts_rankings (
    ranking_date    DATE NOT NULL,
    position        INTEGER NOT NULL,
    player_id       VARCHAR NOT NULL,
    player_name     VARCHAR,
    country_code    VARCHAR,
    prize_money_gbp BIGINT,
    source          VARCHAR NOT NULL,
    PRIMARY KEY (ranking_date, player_id)
);

-- Which downloads are done, so an interrupted download can resume.
CREATE TABLE IF NOT EXISTS ingest_log (
    source     VARCHAR NOT NULL,
    task       VARCHAR NOT NULL,
    rows       INTEGER,
    done_at    TIMESTAMP DEFAULT current_timestamp,
    PRIMARY KEY (source, task)
);
"""


def connect(path: Path | str = DATABASE_PATH) -> duckdb.DuckDBPyConnection:
    """Open (or create) the database and make sure all tables exist."""
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(path))
    con.execute(SCHEMA)
    return con
