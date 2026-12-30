"""OddsPapi adapter (https://oddspapi.io): fixtures and match-winner odds.

Free key: 250 requests per month. One request returns all fixtures of a tournament; one
more returns the odds of all its fixtures for one bookmaker.

Verified against the real API on 2026-11-10:
- the fixtures response for darts (names come as "Surname, First name");
- the structure of the odds response, on a football tournament (fixture -> bookmakerOdds ->
  bookmaker -> markets -> market id -> outcomes -> outcome id -> players -> "0" -> price,
  with `bookmakerOutcomeId` "home" / "away").
Verified on darts on 2026-11-14 (Grand Slam, tournament 597): Pinnacle prices the match
winner in market 191 with "home" / "away" labels, from about 2.6 days before a match;
Unibet.nl and Toto.nl had prices more than 4 days ahead. bet365 returned 2 fixtures, both
suspended, with numeric outcome ids in player order.
Verified on the 2026/27 World Championship (tournament 616) in December 2026: Unibet.nl and
Toto.nl priced round 1 on every fetch from 4 December; Pinnacle listed no prices before the first
match. `parse_match_odds` stops with a clear error if a response looks different, and the
raw response is always saved first.
"""

import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

from scoracle.core.config import require_env

BASE_URL = "https://api.oddspapi.io/v4"
USER_AGENT = "Scoracle/0.1 (hobby forecasting project)"
DARTS_WORLD_CHAMPIONSHIP = 616  # tournament id, verified 2026-11-09
DARTS_GRAND_SLAM = 597  # verified 2026-11-14
MATCH_WINNER_MARKET = "191"
STATUS_FINISHED = 2
# Two odds requests straight after each other get HTTP 429 (seen 2026-11-14). Seconds to
# wait before each new attempt; after the last one the error is raised.
RATE_LIMIT_WAITS = (5, 15, 30)


class OddsFormatError(Exception):
    """The odds response doesn't look like the documentation says."""


@dataclass(frozen=True)
class Fixture:
    fixture_id: str
    player_1: str  # "First name Surname"
    player_2: str
    start_time: str
    finished: bool


@dataclass(frozen=True)
class MatchOdds:
    """Decimal odds of one bookmaker for one match."""

    fixture_id: str
    bookmaker: str
    odds_1: float
    odds_2: float


def readable_name(name: str) -> str:
    """'Humphries, Luke' -> 'Luke Humphries' (names without a comma are left alone)."""
    surname, comma, first = name.partition(",")
    return f"{first.strip()} {surname.strip()}" if comma else name.strip()


class OddsPapiClient:
    def __init__(self, api_key: str | None = None) -> None:
        self._api_key = api_key or require_env("ODDSPAPI_API_KEY")
        self.calls_made = 0

    def get(self, path: str, **params: Any) -> Any:
        """GET one endpoint. The key travels in the query string, so URLs are never logged."""
        query = urllib.parse.urlencode({**params, "apiKey": self._api_key})
        request = urllib.request.Request(
            f"{BASE_URL}/{path}?{query}", headers={"User-Agent": USER_AGENT}
        )
        for wait in (*RATE_LIMIT_WAITS, None):
            self.calls_made += 1
            try:
                with urllib.request.urlopen(request, timeout=30) as response:
                    return json.load(response)
            except urllib.error.HTTPError as error:
                if error.code != 429 or wait is None:
                    raise
                time.sleep(wait)
        raise AssertionError("unreachable")

    def fixtures(self, tournament_id: int) -> list[dict[str, Any]]:
        return self.get("fixtures", tournamentId=tournament_id)

    def odds(self, tournament_id: int, bookmaker: str) -> list[dict[str, Any]]:
        """One bookmaker's odds for a tournament; empty if it has not priced it yet.

        OddsPapi answers HTTP 404 when a bookmaker has no prices for the tournament (seen on
        4 Dec 2026: Pinnacle, a week before the first match). Its message is printed so a
        different cause, such as a misspelt bookmaker, still shows.
        """
        try:
            return self.get("odds-by-tournaments", bookmaker=bookmaker, tournamentIds=tournament_id)
        except urllib.error.HTTPError as error:
            if error.code != 404:
                raise
            message = error.read().decode("utf-8", errors="replace")[:300]
            print(f"{bookmaker}: no odds (HTTP 404: {message})", file=sys.stderr)
            return []


def parse_fixtures(raw: list[dict[str, Any]]) -> list[Fixture]:
    return [
        Fixture(
            fixture_id=item["fixtureId"],
            player_1=readable_name(item["participant1Name"]),
            player_2=readable_name(item["participant2Name"]),
            start_time=item["startTime"],
            finished=item.get("statusId") == STATUS_FINISHED,
        )
        for item in raw
        if item.get("participant1Name") and item.get("participant2Name")
    ]


def parse_match_odds(
    raw: list[dict[str, Any]], bookmaker: str, market_id: str = MATCH_WINNER_MARKET
) -> list[MatchOdds]:
    """Match-winner prices per fixture, for player 1 ("home") and player 2 ("away").

    Fixtures without this market, with a suspended price, or with a price for only one of
    the players are skipped. A different structure raises OddsFormatError, and so does a
    response in which one-sided fixtures are all there is: then the format has changed.
    """
    if not isinstance(raw, list):
        raise OddsFormatError(f"expected a list of fixtures, got {type(raw).__name__}")
    odds = []
    one_sided = two_sided = 0
    for item in raw:
        try:
            markets = item["bookmakerOdds"][bookmaker]["markets"]
        except (KeyError, TypeError) as error:
            raise OddsFormatError(f"no bookmakerOdds/{bookmaker}/markets in a fixture") from error
        market = markets.get(market_id)
        if market is None:
            continue
        try:
            sides = [
                outcome["players"]["0"]
                for _, outcome in sorted(market["outcomes"].items(), key=lambda kv: int(kv[0]))
            ]
            labels = [side.get("bookmakerOutcomeId") for side in sides]
            if set(labels) == {"home", "away"}:  # trust the labels over the order
                sides.sort(key=lambda side: side["bookmakerOutcomeId"] != "home")
            prices = [float(side["price"]) for side in sides]
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            raise OddsFormatError("the match-winner market has an unexpected structure") from error
        if len(prices) == 1:  # one side taken down for now (first seen 30 Dec 2026)
            one_sided += 1
            continue
        if len(prices) != 2:
            raise OddsFormatError(f"expected 2 outcomes for a match winner, got {len(prices)}")
        two_sided += 1
        if all(side.get("active", True) for side in sides):
            odds.append(MatchOdds(item["fixtureId"], bookmaker, prices[0], prices[1]))
    if one_sided and not two_sided:
        raise OddsFormatError("expected 2 outcomes for a match winner, got 1 in every fixture")
    return odds
