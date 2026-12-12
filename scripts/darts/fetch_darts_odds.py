"""Fetch bookmaker odds for the World Championship and add them to odds.csv.

    uv run python scripts/darts/fetch_darts_odds.py                 # 1 + one request per bookmaker
    uv run python scripts/darts/fetch_darts_odds.py --fixtures-only # 1 request: what is listed?
    uv run python scripts/darts/fetch_darts_odds.py --dry-run       # fetch and show, write no odds
    uv run python scripts/darts/fetch_darts_odds.py --tournament 597 --show  # another event

Each price is matched to an open match in our draw (which gives the round) and appended to
events/darts-2026/tournament/odds.csv; older rows stay as the record. Raw responses are kept
in data/raw/oddspapi/ (not in git). Then run scripts/darts/darts_forecast.py.

The free plan allows 250 requests per month; a run uses 4 with the three default bookmakers.
"""

import argparse
import csv
import json
import sys
import time
from datetime import datetime
from pathlib import Path

from event import ODDS_FILE, RULES_FILE, STATE_FILE

from scoracle.core.config import DATA_DIR
from scoracle.core.db import connect
from scoracle.games.darts_pipeline import (
    PlayerDirectory,
    bracket_only,
    bracket_results,
    real_draw,
    rounds_from_rules,
)
from scoracle.games.rules import load_rules
from scoracle.sources.oddspapi import (
    DARTS_WORLD_CHAMPIONSHIP,
    OddsFormatError,
    OddsPapiClient,
    parse_fixtures,
    parse_match_odds,
)
from scoracle.sports.darts.state import ODDS_COLUMNS, load_state

RAW_DIR = DATA_DIR / "raw" / "oddspapi"
# Pinnacle as the sharp price; Unibet.nl and Toto.nl because they price days earlier
# (explained on the site: website/darts-2026/method/market-odds.qmd).
DEFAULT_BOOKMAKERS = ["pinnacle", "unibet.nl", "toto.nl"]
# OddsPapi refuses an odds request sent straight after another one (HTTP 429).
SECONDS_BETWEEN_BOOKMAKERS = 6


def save_raw(name: str, payload: object, now: datetime) -> Path:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    path = RAW_DIR / f"{now:%Y%m%d-%H%M}-{name}.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--bookmakers", nargs="+", default=DEFAULT_BOOKMAKERS)
    parser.add_argument("--tournament", type=int, default=DARTS_WORLD_CHAMPIONSHIP)
    parser.add_argument("--fixtures-only", action="store_true")
    parser.add_argument("--dry-run", action="store_true", help="write nothing to odds.csv")
    parser.add_argument("--show", action="store_true", help="only print the prices found")
    args = parser.parse_args()
    now = datetime.now().astimezone()

    client = OddsPapiClient()
    raw_fixtures = client.fixtures(args.tournament)
    save_raw("fixtures", raw_fixtures, now)
    upcoming = {f.fixture_id: f for f in parse_fixtures(raw_fixtures) if not f.finished}
    print(f"{len(upcoming)} upcoming matches listed for tournament {args.tournament}")
    if args.fixtures_only or not upcoming:
        for f in sorted(upcoming.values(), key=lambda f: f.start_time):
            print(f"  {f.start_time[:16]}  {f.player_1} v {f.player_2}")
        print(f"Requests used: {client.calls_made}")
        return

    state = load_state(STATE_FILE)
    con = connect()
    directory = PlayerDirectory(con, state.aliases)
    con.close()
    draw = real_draw(state, directory)
    # Without a draw (or with --show, for a rehearsal on another tournament) the prices are
    # only shown: there is nothing to match them to.
    show_only = args.show or draw is None
    round_of = {}
    if not show_only:
        rounds = rounds_from_rules(load_rules(RULES_FILE))
        bracket = bracket_only(draw, rounds, bracket_results(state, directory))
        round_of = {frozenset((a, b)): rounds[r].name for r, a, b in bracket.fixtures()}

    rows, unmatched = [], set()
    for position, bookmaker in enumerate(args.bookmakers):
        if position:
            time.sleep(SECONDS_BETWEEN_BOOKMAKERS)
        raw_odds = client.odds(args.tournament, bookmaker)
        raw_path = save_raw(f"odds-{bookmaker}", raw_odds, now)
        try:
            prices = parse_match_odds(raw_odds, bookmaker)
        except OddsFormatError as error:
            # One bookmaker's response must not cost the others' prices (11 Dec 2026:
            # Pinnacle's first response listed a fixture without any odds).
            print(
                f"Skipped {bookmaker}: could not read its odds ({error}). The raw response is "
                f"in {raw_path}; `parse_match_odds` in src/scoracle/sources/oddspapi.py may "
                "need adjusting to it."
            )
            continue
        for price in prices:
            fixture = upcoming.get(price.fixture_id)
            if fixture is None:
                continue
            if show_only:
                print(f"  {fixture.player_1} {price.odds_1} v {price.odds_2} {fixture.player_2}")
                continue
            a, b = directory.id_of(fixture.player_1), directory.id_of(fixture.player_2)
            rnd = round_of.get(frozenset((a, b)))
            if rnd is None:
                unmatched.add(f"{fixture.player_1} v {fixture.player_2}")
                continue
            rows.append(
                [
                    now.isoformat(timespec="minutes"),
                    rnd,
                    directory.name_of(a),
                    directory.name_of(b),
                    bookmaker,
                    price.odds_1,
                    price.odds_2,
                ]
            )
        print(f"{bookmaker}: {len(prices)} matches priced")

    if unmatched:
        print("Not an open match in our draw (name spelling, or results not entered yet?):")
        print("\n".join(f"  {name}" for name in sorted(unmatched)))
    if rows and not args.dry_run:
        is_new = not ODDS_FILE.exists()
        with ODDS_FILE.open("a", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            if is_new:
                writer.writerow(ODDS_COLUMNS)
            writer.writerows(rows)
    verb = "Would add" if args.dry_run else "Added"
    print(f"{verb} {len(rows)} prices. Requests used: {client.calls_made}")


if __name__ == "__main__":
    main()
