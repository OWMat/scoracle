"""Download PDC results and the Order of Merit into the local database.

    uv run python scripts/darts/ingest_darts.py --from 2024-11-01 --to 2026-11-02

Safe to run again: finished downloads are skipped, so after hitting the daily limit
(500 calls on the free key) just run the same command the next day.
"""

import argparse
import sys

from scoracle.core.db import connect
from scoracle.sources.dartsapi import (
    DailyLimitReached,
    DartsApiClient,
    ingest_order_of_merit,
    ingest_pdc_results,
)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--from", dest="date_from", required=True, help="YYYY-MM-DD")
    parser.add_argument("--to", dest="date_to", required=True, help="YYYY-MM-DD")
    args = parser.parse_args()

    con = connect()
    client = DartsApiClient()
    try:
        print(f"Order of Merit: {ingest_order_of_merit(con, client)} players")
        print(f"PDC results {args.date_from} to {args.date_to}:")
        total = ingest_pdc_results(con, client, args.date_from, args.date_to)
        print(f"Done: {total} new matches, {client.calls_made} API calls")
    except DailyLimitReached:
        print(f"Daily limit reached after {client.calls_made} calls. Run again tomorrow.")
    finally:
        count = con.execute("SELECT count(*) FROM darts_results").fetchone()[0]
        print(f"Database now holds {count} matches.")
        con.close()


if __name__ == "__main__":
    main()
