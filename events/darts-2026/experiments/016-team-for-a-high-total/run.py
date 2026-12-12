"""Experiment 016: should the team aim for a high total instead of the highest average?

Starts from the team of the current forecast (reports/wc-player-forecast.csv, chosen by
expected points) and hill-climbs on 20,000 simulated tournaments towards three objectives:
the mean team total, its 90th and its 99th percentile. Every team is then checked on 50,000
fresh simulated tournaments, together with every swap the searches found on its own.
Once `my_team` is set in state.yaml, the forecast's team (the start) is the entered team.
The write-up is in README.md next to this file.

    uv run python events/darts-2026/experiments/016-team-for-a-high-total/run.py

Takes about an hour (pure Python; running time is no constraint).
"""

import argparse
import csv
import random
import sys
from collections.abc import Callable
from statistics import mean

from scoracle.core.config import PROJECT_ROOT
from scoracle.games.darts_manager import PathSummary, summarise_path, team_total

sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "darts"))
import darts_forecast as pipeline  # noqa: E402  (the forecast script, reused as a module)

FORECAST_CSV = PROJECT_ROOT / "events" / "darts-2026" / "reports" / "wc-player-forecast.csv"
EXTRA_CANDIDATES = 8  # per category, on top of the players needed
SEARCH_SIMULATIONS, CHECK_SIMULATIONS = 20_000, 50_000
SEARCH_SEED, CHECK_SEED, BOOTSTRAP_SEED = 1, 99, 7
# The confirmation test (--confirm): tournaments never used for a choice.
CONFIRM_SIMULATIONS, CONFIRM_SEED = 100_000, 2027
BOOTSTRAP_RESAMPLES = 200

Team = dict[str, str]  # player -> category


def quantile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


OBJECTIVES: dict[str, Callable[[list[float]], float]] = {
    "mean": mean,
    "q90": lambda totals: quantile(totals, 0.90),
    "q99": lambda totals: quantile(totals, 0.99),
}


def totals_of(summaries: list[PathSummary], team: set[str] | Team) -> list[float]:
    return [team_total(summary, team) for summary in summaries]


def climb(summaries: list[PathSummary], team: Team, pool: Team, objective, name) -> Team:
    """Keep making the single best swap within a category while the objective goes up."""
    current = dict(team)
    best = objective(totals_of(summaries, current))
    while True:
        best_swap = None
        for leaving, category in current.items():
            for candidate, candidate_category in pool.items():
                if candidate in current or candidate_category != category:
                    continue
                trial = (current.keys() - {leaving}) | {candidate}
                score = objective(totals_of(summaries, trial))
                if score > best:
                    best, best_swap = score, (leaving, candidate)
        if best_swap is None:
            return current
        leaving, candidate = best_swap
        current[candidate] = current.pop(leaving)
        print(f"    swap {name(leaving)} -> {name(candidate)}: {best:.1f}", flush=True)


def bootstrap_interval(
    base: list[float], other: list[float], statistic: Callable[[list[float]], float]
) -> tuple[float, float]:
    """95% interval of statistic(other) - statistic(base) over paired resamples."""
    rng = random.Random(BOOTSTRAP_SEED)
    n = len(base)
    differences = []
    for _ in range(BOOTSTRAP_RESAMPLES):
        idx = [rng.randrange(n) for _ in range(n)]
        differences.append(statistic([other[i] for i in idx]) - statistic([base[i] for i in idx]))
    differences.sort()
    low = differences[int(0.025 * BOOTSTRAP_RESAMPLES)]
    high = differences[int(0.975 * BOOTSTRAP_RESAMPLES) - 1]
    return low, high


def forecast_team_and_pool(needed: dict[str, int], id_of: dict[str, str]) -> tuple[Team, Team]:
    """The forecast's team and the candidates, keyed by the player ids of the draw."""
    with FORECAST_CSV.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    team = {id_of[r["player"]]: r["category"] for r in rows if r["picked_scorito"] == "1"}
    pool = dict(team)
    for category, count in needed.items():
        ranked = sorted(
            (r for r in rows if r["category"] == category),
            key=lambda r: -float(r["points_scorito"]),
        )
        pool.update({id_of[r["player"]]: category for r in ranked[: count + EXTRA_CANDIDATES]})
    return team, pool


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    setup = pipeline.load_setup(2026, pipeline.STATE_FILE, pipeline.ODDS_FILE, live_ratings=True)
    tournament = setup.tournament()
    table = setup.tables[setup.baseline]
    name = setup.directory.name_of
    id_of = {name(player): player for player in tournament.draw}
    start, pool = forecast_team_and_pool(setup.players_per_category, id_of)
    assert len(start) == sum(setup.players_per_category.values()), "no team in the forecast"
    missing = set(pool) - set(tournament.draw)
    assert not missing, f"names not in the draw: {missing}"

    def summaries(n: int, seed: int) -> list[PathSummary]:
        return [
            summarise_path(path, tournament, pool, table, setup.captain_multiplier)
            for path in tournament.simulate_paths(n, seed)
        ]

    print(f"Search: {SEARCH_SIMULATIONS:,} tournaments, {len(pool)} candidates", flush=True)
    search = summaries(SEARCH_SIMULATIONS, SEARCH_SEED)
    teams: dict[str, Team] = {"expected points (start)": start}
    for goal, objective in OBJECTIVES.items():
        print(f"  objective {goal}", flush=True)
        teams[f"search on {goal}"] = climb(search, start, pool, objective, name)
    del search
    # Added after the first results (10 Dec 2026): every swap found by a search, on its own,
    # so that a package of swaps cannot hide one that costs in the ordinary tournaments.
    single_swaps = {
        (out, new)
        for team in list(teams.values())
        for out, new in zip(
            sorted(set(start) - set(team), key=start.get),
            sorted(set(team) - set(start), key=team.get),
            strict=True,
        )
    }
    for out, new in sorted(single_swaps, key=lambda swap: (start[swap[0]], name(swap[1]))):
        team = dict(start)
        team[new] = team.pop(out)
        teams[f"only {name(new)} for {name(out)}"] = team

    print(f"Check: {CHECK_SIMULATIONS:,} fresh simulated tournaments", flush=True)
    totals: dict[str, list[float]] = {label: [] for label in teams}
    for path in tournament.simulate_paths(CHECK_SIMULATIONS, CHECK_SEED):
        summary = summarise_path(path, tournament, pool, table, setup.captain_multiplier)
        for label, team in teams.items():
            totals[label].append(team_total(summary, team))

    base = totals["expected points (start)"]
    threshold = quantile(base, 0.99)
    stats = {
        "mean": mean,
        "q10": lambda totals: quantile(totals, 0.10),
        "median": lambda totals: quantile(totals, 0.50),
        "q90": OBJECTIVES["q90"],
        "q99": OBJECTIVES["q99"],
        f"P(total >= {threshold:.0f})": lambda t: sum(x >= threshold for x in t) / len(t),
    }
    print("\n| Team | " + " | ".join(stats) + " | Better / worse than start | Swaps |")
    print("|---|" + "---:|" * len(stats) + "---|---|")
    for row_label, team in teams.items():
        cells = []
        for label, statistic in stats.items():
            value = statistic(totals[row_label])
            shown = f"{value:.1%}" if label.startswith("P(") else f"{value:.0f}"
            if row_label != "expected points (start)":
                low, high = bootstrap_interval(base, totals[row_label], statistic)
                scale, unit = (100, " pt") if label.startswith("P(") else (1, "")
                shown += f" ({low * scale:+.1f} to {high * scale:+.1f}{unit})"
            cells.append(shown)
        out = sorted(set(start) - set(team), key=start.get)
        new = sorted(set(team) - set(start), key=team.get)
        swaps = ", ".join(
            f"{name(o)} ({start[o]}) -> {name(n)}" for o, n in zip(out, new, strict=True)
        )
        pairs = list(zip(totals[row_label], base, strict=True))
        better = sum(a > b for a, b in pairs) / len(pairs)
        worse = sum(a < b for a, b in pairs) / len(pairs)
        print(
            f"| {row_label} | " + " | ".join(cells) + f" | {better:.0%} / {worse:.0%}"
            f" | {swaps or 'none'} |"
        )


def confirm(swap_in: str, swap_out: str) -> None:
    """Confirmation test, rule fixed on 10 Dec 2026 before the run: the team with `swap_in`
    beats the team with `swap_out` only if the 95% interval of the mean difference and of
    the difference at the 90th percentile both lie above zero, on 100,000 tournaments with
    a seed never used for a choice. Otherwise the expected-points pick stays."""
    sys.stdout.reconfigure(encoding="utf-8")
    setup = pipeline.load_setup(2026, pipeline.STATE_FILE, pipeline.ODDS_FILE, live_ratings=True)
    tournament = setup.tournament()
    table = setup.tables[setup.baseline]
    name = setup.directory.name_of
    id_of = {name(player): player for player in tournament.draw}
    start, pool = forecast_team_and_pool(setup.players_per_category, id_of)
    with_in = dict(start) if id_of[swap_in] in start else None
    if with_in is None:
        with_in = dict(start)
        with_in[id_of[swap_in]] = with_in.pop(id_of[swap_out])
    with_out = dict(with_in)
    with_out[id_of[swap_out]] = with_out.pop(id_of[swap_in])
    pool = {**pool, **with_in, **with_out}
    totals: dict[str, list[float]] = {"in": [], "out": []}
    for path in tournament.simulate_paths(CONFIRM_SIMULATIONS, CONFIRM_SEED):
        summary = summarise_path(path, tournament, pool, table, setup.captain_multiplier)
        totals["in"].append(team_total(summary, with_in))
        totals["out"].append(team_total(summary, with_out))
    print(
        f"{swap_in} (in) against {swap_out} (out), {CONFIRM_SIMULATIONS:,} tournaments,"
        f" seed {CONFIRM_SEED}"
    )
    passed = True
    for label, statistic in [
        ("mean", mean),
        ("10th pct.", lambda v: quantile(v, 0.10)),
        ("median", lambda v: quantile(v, 0.50)),
        ("90th pct.", OBJECTIVES["q90"]),
        ("99th pct.", OBJECTIVES["q99"]),
    ]:
        a, b = statistic(totals["out"]), statistic(totals["in"])
        low, high = bootstrap_interval(totals["out"], totals["in"], statistic)
        print(
            f"  {label:<10} {a:8.1f} -> {b:8.1f}  difference {b - a:+6.1f}"
            f" ({low:+.1f} to {high:+.1f})"
        )
        if label in ("mean", "90th pct.") and low <= 0:
            passed = False
    pairs = list(zip(totals["in"], totals["out"], strict=True))
    differences = sorted(a - b for a, b in pairs)
    n = len(pairs)
    print(
        f"  {swap_in} better in {sum(a > b for a, b in pairs) / n:.1%}, equal in"
        f" {sum(a == b for a, b in pairs) / n:.1%}, worse in"
        f" {sum(a < b for a, b in pairs) / n:.1%}; differences 5%-95%:"
        f" {differences[int(0.05 * n)]:+.0f} to {differences[int(0.95 * n)]:+.0f}"
    )
    print(f"  Rule: {'PASSED, keep ' + swap_in if passed else 'NOT PASSED, keep ' + swap_out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--confirm",
        nargs=2,
        metavar=("IN", "OUT"),
        help="confirmation test of one swap, e.g. 'Kevin Doets' 'Ross Smith'",
    )
    args = parser.parse_args()
    if args.confirm:
        confirm(*args.confirm)
    else:
        main()
