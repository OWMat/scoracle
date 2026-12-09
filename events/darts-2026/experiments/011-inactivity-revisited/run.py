"""Experiment 011: is our inactivity decay too harsh?

v1.3.1 pulls a player's rating towards the outsider level after 60 days without a match
(half the distance every 180 days). This compares it with what other rating systems do:
no decay (chess), slower or capped decay, and a Glicko-style "comeback boost" where the
rating stays put but the first matches back count more.

    uv run python events/darts-2026/experiments/011-inactivity-revisited/run.py
    uv run python events/darts-2026/experiments/011-inactivity-revisited/run.py --quick
"""

import sys
from dataclasses import replace
from datetime import date
from math import log

from scoracle.core.db import connect
from scoracle.sports.darts.backtest import load_matches
from scoracle.sports.darts.elo import EloConfig, Match, RatedMatch, expected_score, run_elo
from scoracle.sports.darts.walkforward import (
    MAIN_METRIC,
    RETURNING,
    quarterly_folds,
    rolling_origin,
    walk_forward,
)

# Model v1.3.1 (git tag darts-elo-v1.3.1), pinned explicitly so this keeps reproducing.
V1_3_1 = EloConfig(
    inactivity_grace_days=60,
    inactivity_half_life_days=180.0,
    inactivity_max_loss=None,
    return_boost_days=None,
)
NO_DECAY = replace(V1_3_1, inactivity_grace_days=None)
VARIANTS: dict[str, EloConfig] = {
    "v1.3.1 (grace 60, half-life 180)": V1_3_1,
    "no decay (chess)": NO_DECAY,
    "half-life 365": replace(V1_3_1, inactivity_half_life_days=365.0),
    "half-life 730": replace(V1_3_1, inactivity_half_life_days=730.0),
    "grace 120, half-life 180": replace(V1_3_1, inactivity_grace_days=120),
    "grace 120, half-life 365": replace(
        V1_3_1, inactivity_grace_days=120, inactivity_half_life_days=365.0
    ),
    "capped: lose at most 25%": replace(V1_3_1, inactivity_max_loss=0.25),
    "capped: lose at most 50%": replace(V1_3_1, inactivity_max_loss=0.50),
    "no decay + comeback K x1.5 (5)": replace(
        NO_DECAY, return_boost_days=90, return_boost_multiplier=1.5, return_boost_matches=5
    ),
    "no decay + comeback K x2 (10)": replace(
        NO_DECAY, return_boost_days=90, return_boost_multiplier=2.0, return_boost_matches=10
    ),
    "v1.3.1 + comeback K x1.5 (5)": replace(
        V1_3_1, return_boost_days=90, return_boost_multiplier=1.5, return_boost_matches=5
    ),
    "half-life 365 + comeback x1.5 (5)": replace(
        V1_3_1,
        inactivity_half_life_days=365.0,
        return_boost_days=90,
        return_boost_multiplier=1.5,
        return_boost_matches=5,
    ),
}
TODAY = date(2026, 11, 10)
TOURNAMENT_START = date(2026, 12, 11)
SCORE_FROM = date(2025, 7, 1)  # same start as the walk-forward test period
RETURN_DAYS = 90
STRONG_RATING = 1700.0


MatchKey = tuple[date, str, str, str | None]


def match_key(match: Match) -> MatchKey:
    return (match.played_on, match.winner, match.loser, match.round)


def is_comeback(rated: RatedMatch) -> tuple[bool, bool] | None:
    """(winner is back, loser is back) if exactly one player returns after `RETURN_DAYS`+
    days in a test-period match, else None."""
    if rated.match.played_on < SCORE_FROM:
        return None
    winner_back = (rated.winner_days_off or 0) >= RETURN_DAYS
    loser_back = (rated.loser_days_off or 0) >= RETURN_DAYS
    return (winner_back, loser_back) if winner_back != loser_back else None


def strong_comebacks(matches: list[Match]) -> set[MatchKey]:
    """Comeback matches of players who left with a rating of `STRONG_RATING` or more.

    Chosen with the no-decay ratings (the rating a player left with), so every variant is
    scored on exactly the same matches. These are the players a decay rule really changes.
    """
    _, history = run_elo(matches, NO_DECAY)
    keys = set()
    for rated in history:
        back = is_comeback(rated)
        if back and (rated.winner_rating if back[0] else rated.loser_rating) >= STRONG_RATING:
            keys.add(match_key(rated.match))
    return keys


def returner_calibration(
    history: list[RatedMatch], only: set[MatchKey] | None = None
) -> tuple[float, float, int, float]:
    """For players in their first match back: mean predicted win chance, actual win rate,
    number of matches and log loss. Uses every match (also minor events) and the plain Elo
    expectation, so the sample is as large as possible."""
    predicted, won, losses = [], [], []
    for rated in history:
        back = is_comeback(rated)
        if back is None or (only is not None and match_key(rated.match) not in only):
            continue
        p_winner = expected_score(rated.winner_rating, rated.loser_rating)
        predicted.append(p_winner if back[0] else 1 - p_winner)
        won.append(back[0])
        losses.append(-log(p_winner))
    n = len(won)
    return sum(predicted) / n, sum(won) / n, n, sum(losses) / n


BREAKS = [(30, 60), (61, 89), (90, 179), (180, 10_000)]  # days without a match
BREAK_VARIANTS = [
    "v1.3.1 (grace 60, half-life 180)",
    "no decay (chess)",
    "half-life 365",
    "capped: lose at most 25%",
]


def by_length_of_break(matches: list[Match]) -> None:
    """Strong players' first match back, split by how long they were away: how often did
    they win, and what did each variant predict? The opponent must have played in the last
    30 days. 30-60 days is inside the grace period (no decay yet) and serves as reference."""
    _, reference = run_elo(matches, NO_DECAY)
    histories = {name: run_elo(matches, VARIANTS[name])[1] for name in BREAK_VARIANTS}
    print(f"\nStrong players (left with {STRONG_RATING:.0f}+) in their first match back:")
    print(
        f"{'days away':<12}{'n':>5}{'won':>8}"
        + "".join(f"{n.split(' (')[0].split(':')[0]:>18}" for n in BREAK_VARIANTS)
    )
    for low, high in BREAKS:
        back: dict[MatchKey, bool] = {}  # match -> was the returning player the winner?
        for rated in reference:
            if rated.match.played_on < SCORE_FROM:
                continue
            winner_off, loser_off = rated.winner_days_off or 0, rated.loser_days_off or 0
            winner_back, loser_back = low <= winner_off <= high, low <= loser_off <= high
            if winner_back == loser_back or (loser_off if winner_back else winner_off) >= 30:
                continue
            if (rated.winner_rating if winner_back else rated.loser_rating) >= STRONG_RATING:
                back[match_key(rated.match)] = winner_back
        cells = []
        for name in BREAK_VARIANTS:
            predicted = []
            for rated in histories[name]:
                winner_back = back.get(match_key(rated.match))
                if winner_back is not None:
                    p_winner = expected_score(rated.winner_rating, rated.loser_rating)
                    predicted.append(p_winner if winner_back else 1 - p_winner)
            cells.append(f"{sum(predicted) / len(predicted):>18.1%}")
        label = f"{low}-{high}" if high < 10_000 else f"{low}+"
        won = sum(back.values()) / len(back)
        print(f"{label:<12}{len(back):>5}{won:>8.1%}" + "".join(cells))


def print_decays(title: str, rows: list[tuple], top: int) -> None:
    rows.sort(reverse=True)
    affected = sum(1 for drop, *_ in rows if drop >= 10)
    print(f"\n{title}: {affected} of {len(rows)} players lose 10+ points")
    print(f"{'player':<26}{'last match':>12}{'before':>8}{'after':>7}{'lost':>7}")
    for drop, name, raw, now, last in rows[:top]:
        print(f"{name:<26}{last!s:>12}{raw:>8.0f}{now:>7.0f}{drop:>7.0f}")


def biggest_decays(matches: list[Match], names: dict[str, str], world_top: list[str]) -> None:
    """Who does the v1.3.1 decay hit: among all rated players today, and among a World
    Championship-like field (top 128 of the Order of Merit) on the opening day."""
    elo, _ = run_elo(matches, V1_3_1)

    def rows(players: list[str], on: date) -> list[tuple]:
        return [
            (
                elo.ratings[p] - elo.rating(p, on=on),
                names.get(p, p),
                elo.ratings[p],
                elo.rating(p, on=on),
                elo.last_played[p],
            )
            for p in players
            if p in elo.ratings
        ]

    established = [p for p, n in elo.matches_played.items() if n >= 30]
    print_decays(f"v1.3.1 decay on {TODAY}, players with 30+ matches", rows(established, TODAY), 12)
    print_decays(
        f"v1.3.1 decay on {TOURNAMENT_START}, top 128 Order of Merit (no new results)",
        rows(world_top, TOURNAMENT_START),
        6,
    )


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    con = connect()
    matches = load_matches(con)
    names = dict(
        con.execute(
            "SELECT winner_id, winner_name FROM darts_results "
            "UNION SELECT loser_id, loser_name FROM darts_results"
        ).fetchall()
    )
    world_top = [
        row[0]
        for row in con.execute(
            """SELECT player_id FROM darts_rankings
               WHERE ranking_date = (SELECT max(ranking_date) FROM darts_rankings)
               ORDER BY position LIMIT 128"""
        ).fetchall()
    ]
    con.close()
    if "--quick" in sys.argv:  # skip the slow comparison table
        by_length_of_break(matches)
        biggest_decays(matches, names, world_top)
        return

    def ll(scores: dict, group: str) -> float:
        return scores[group]["Elo + format"].log_loss

    folds = quarterly_folds()
    strong = strong_comebacks(matches)
    baseline = rolling_origin(matches, folds, V1_3_1)
    print(
        f"{'variant':<36}{'Maj+WC':>8}{'better':>8}{'All':>8}{'better':>8}{'WC':>7}"
        f"{'back 90d+':>10}{'all comebacks: predicted / won':>32}"
        f"{'strong comebacks: predicted / won, log loss':>46}"
    )
    for name, config in VARIANTS.items():
        res = baseline if config is V1_3_1 else rolling_origin(matches, folds, config)
        pairs = list(zip(baseline, res, strict=True))
        better_main = sum(ll(s, MAIN_METRIC) < ll(b, MAIN_METRIC) for (_, b), (_, s) in pairs)
        better_all = sum(ll(s, "All") < ll(b, "All") for (_, b), (_, s) in pairs)
        whole = walk_forward(matches, config).scores()
        _, history = run_elo(matches, config)
        pred, won, n, _ = returner_calibration(history)
        pred_s, won_s, n_s, loss_s = returner_calibration(history, only=strong)
        print(
            f"{name:<36}{sum(ll(s, MAIN_METRIC) for _, s in res) / len(res):>8.4f}"
            f"{better_main:>6}/6{sum(ll(s, 'All') for _, s in res) / len(res):>8.4f}"
            f"{better_all:>6}/6{ll(whole, 'World Championship'):>7.3f}"
            f"{ll(whole, RETURNING):>10.3f}"
            f"{f'{pred:.1%} / {won:.1%} ({n})':>32}"
            f"{f'{pred_s:.1%} / {won_s:.1%} ({n_s}), {loss_s:.3f}':>46}"
        )
    n_back = walk_forward(matches, V1_3_1).scores()[RETURNING]["Elo + format"].n
    print(f"\n'back 90d+' = log loss on {n_back} tour-level test matches with a returning player")
    by_length_of_break(matches)
    biggest_decays(matches, names, world_top)


if __name__ == "__main__":
    main()
