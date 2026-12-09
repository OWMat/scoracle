"""Experiment 015: how should the bookmaker's margin be removed from match odds?

Compares three ways of turning a pair of decimal odds into a probability:

- normalisation: each implied probability divided by their sum;
- Shin's method (Shin 1993), solved in its general form and checked against the closed
  form for two outcomes (half the margin off each player);
- the power method (Clarke, Kovalchik and Ingram 2017).

There are no darts odds with results to score the methods on, so this script measures how
far they differ: on a grid of prices, and on the prices downloaded during the Grand Slam of
Darts 2026 if the raw responses are still in data/raw/oddspapi/ (they are not in git). The
choice itself rests on the published comparisons listed in the write-up.

    uv run python events/darts-2026/experiments/015-margin-removal/run.py
"""

import json
import sys
from collections.abc import Callable
from math import sqrt
from statistics import median

from scoracle.core.config import DATA_DIR
from scoracle.sources.oddspapi import parse_fixtures, parse_match_odds
from scoracle.sports.darts.odds import blend, implied_probability, normalised_probability

RAW_DIR = DATA_DIR / "raw" / "oddspapi"
BOOKMAKERS = ("pinnacle", "unibet.nl", "toto.nl")
MARKET_WEIGHT = 0.7
# Favourite and outsider prices, from an even match to the largest gaps seen in round 1.
PRICE_GRID = [
    (1.80, 2.05),
    (1.54, 2.48),
    (1.22, 4.07),
    (1.08, 8.00),
    (1.04, 11.0),
    (1.02, 15.0),
    (1.01, 21.0),
    (1.005, 26.0),
]

Method = Callable[[float, float], float]


def bisect(too_low: Callable[[float], bool], low: float, high: float) -> float:
    """The point between low and high where `too_low` turns from True to False."""
    for _ in range(200):
        middle = (low + high) / 2
        low, high = (middle, high) if too_low(middle) else (low, middle)
    return low


def shin_general(odds_a: float, odds_b: float) -> float:
    """Shin's method as defined for any number of outcomes: the share z of insider money is
    chosen so that the probabilities sum to 1."""
    raw = [1 / odds_a, 1 / odds_b]
    total = sum(raw)

    def probabilities(z: float) -> list[float]:
        return [(sqrt(z * z + 4 * (1 - z) * r * r / total) - z) / (2 * (1 - z)) for r in raw]

    z = bisect(lambda z: sum(probabilities(z)) > 1, 0.0, 0.999)
    return probabilities(z)[0]


def power(odds_a: float, odds_b: float) -> float:
    """Each implied probability raised to the same power k, chosen so that they sum to 1."""
    raw = [1 / odds_a, 1 / odds_b]
    k = bisect(lambda k: sum(r**k for r in raw) > 1, 1.0, 100.0)
    return raw[0] ** k


METHODS: dict[str, Method] = {
    "normalised": normalised_probability,
    "Shin": implied_probability,
    "power": power,
}


def check_closed_form() -> float:
    """Largest difference between Shin's general solution and half-the-margin-off-each."""
    return max(
        abs(shin_general(outsider, favourite) - implied_probability(outsider, favourite))
        for favourite, outsider in PRICE_GRID
    )


def print_grid() -> None:
    print("\nOutsider's probability on a grid of prices")
    print("| Favourite | Outsider | Margin | Normalised | Shin | Power |")
    print("|---|---|---|---|---|---|")
    for favourite, outsider in PRICE_GRID:
        margin = 1 / favourite + 1 / outsider - 1
        cells = " | ".join(f"{m(outsider, favourite):.1%}" for m in METHODS.values())
        print(f"| {favourite} | {outsider} | {margin:.1%} | {cells} |")


def print_blend() -> None:
    print(f"\nAfter the blend (market weight {MARKET_WEIGHT}), model equal to the normalised price")
    print("| Normalised | Shin | Blend with normalised | Blend with Shin | Relative change |")
    print("|---|---|---|---|---|")
    for favourite, outsider in PRICE_GRID:
        simple = normalised_probability(outsider, favourite)
        shin = implied_probability(outsider, favourite)
        before = blend(simple, simple, MARKET_WEIGHT)
        after = blend(simple, shin, MARKET_WEIGHT)
        change = after / before - 1
        print(f"| {simple:.1%} | {shin:.1%} | {before:.1%} | {after:.1%} | {change:+.0%} |")


def saved_prices() -> dict[str, list[tuple[float, float]]]:
    """Match name -> the prices of each bookmaker, from the newest saved raw responses."""
    fixture_files = sorted(RAW_DIR.glob("2026*-fixtures.json"))
    if not fixture_files:
        return {}
    fixtures = {
        f.fixture_id: f
        for f in parse_fixtures(json.loads(fixture_files[-1].read_text(encoding="utf-8")))
    }
    prices: dict[str, list[tuple[float, float]]] = {}
    for bookmaker in BOOKMAKERS:
        odds_files = sorted(RAW_DIR.glob(f"2026*-odds-{bookmaker}.json"))
        if not odds_files:
            continue
        raw = json.loads(odds_files[-1].read_text(encoding="utf-8"))
        for price in parse_match_odds(raw, bookmaker):
            fixture = fixtures.get(price.fixture_id)
            if fixture is not None:
                name = f"{fixture.player_1} v {fixture.player_2}"
                prices.setdefault(name, []).append((price.odds_1, price.odds_2))
    return prices


def print_saved_matches() -> None:
    prices = saved_prices()
    if not prices:
        print("\nNo saved OddsPapi responses in data/raw/oddspapi/: the match table is skipped.")
        return
    print(f"\nOutsider's probability in {len(prices)} priced matches (median over bookmakers)")
    print("| Match | Bookmakers | Normalised | Shin | Power | Shin − normalised |")
    print("|---|---|---|---|---|---|")
    rows = []
    for name, pairs in prices.items():
        first = {label: median(m(a, b) for a, b in pairs) for label, m in METHODS.items()}
        flip = first["normalised"] > 0.5  # report the outsider, whichever side they are on
        outsider = {label: 1 - p if flip else p for label, p in first.items()}
        rows.append((outsider["normalised"], name, len(pairs), outsider))
    for _, name, count, p in sorted(rows):
        difference = (p["Shin"] - p["normalised"]) * 100
        print(
            f"| {name} | {count} | {p['normalised']:.1%} | {p['Shin']:.1%} | {p['power']:.1%} "
            f"| {difference:+.1f} |"
        )


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"Shin, general solution against the closed form: largest gap {check_closed_form():.1e}")
    print_grid()
    print_blend()
    print_saved_matches()


if __name__ == "__main__":
    main()
