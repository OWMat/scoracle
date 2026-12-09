"""Experiment 013: does choosing the team with the captain in mind beat choosing by
expected points alone?

The pipeline picks the players with the highest expected points per category. That ignores
the captain (a quarter to a half of all points) and that teammates can meet each other.
Here a hill climb swaps players as long as the *simulated team total, captain included*
goes up, and the result is checked on fresh simulations the search never saw.

Uses whatever draw and points tables the pipeline currently has (placeholder or real), so
it can be repeated on draw day.

    uv run python events/darts-2026/experiments/013-captain-aware-team/run.py
"""

import sys
from statistics import mean, stdev

from scoracle.core.config import PROJECT_ROOT
from scoracle.games.darts_manager import (
    improve_team,
    mean_team_total,
    pick_team,
    player_values,
    summarise_path,
    team_total,
)

sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "darts"))
import darts_forecast as pipeline  # noqa: E402  (the forecast script, reused as a module)

EXTRA_CANDIDATES = 5  # per category, on top of the players already picked
SEARCH_SIMULATIONS, CHECK_SIMULATIONS = 4_000, 10_000
SEARCH_SEED, CHECK_SEED = 1, 99


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    setup = pipeline.load_setup(2026, pipeline.STATE_FILE, pipeline.ODDS_FILE)
    tournament = setup.tournament()
    probs = tournament.exact()
    name = setup.directory.name_of
    print(
        f"{'points table':<12}{'by exp. points':>15}{'gain in search':>16}"
        f"{'gain on fresh':>24}  swaps"
    )
    for scenario, table in setup.tables.items():
        values = player_values(probs, setup.categories, table)
        picked = pick_team(values, setup.players_per_category)
        team = {v.player: v.category for v in picked}
        pool = {
            v.player: category
            for category, needed in setup.players_per_category.items()
            for v in [v for v in values if v.category == category][: needed + EXTRA_CANDIDATES]
        }

        def summaries(n: int, seed: int, table=table, pool=pool) -> list:
            return [
                summarise_path(path, tournament, pool, table, setup.captain_multiplier)
                for path in tournament.simulate_paths(n, seed)
            ]

        search = summaries(SEARCH_SIMULATIONS, SEARCH_SEED)
        improved = improve_team(search, team, pool)
        search_gain = mean_team_total(search, improved) - mean_team_total(search, team)
        fresh = summaries(CHECK_SIMULATIONS, CHECK_SEED)
        gains = [team_total(s, improved) - team_total(s, team) for s in fresh]
        margin = 2 * stdev(gains) / len(gains) ** 0.5 if any(gains) else 0.0
        swaps = ", ".join(
            f"{name(out)} -> {name(new)}"
            for out, new in zip(
                sorted(set(team) - set(improved), key=team.get),
                sorted(set(improved) - set(team), key=improved.get),
                strict=True,
            )
        )
        print(
            f"{scenario:<12}{mean_team_total(fresh, team):>15.0f}{search_gain:>+16.1f}"
            f"{f'{mean(gains):+.1f} ± {margin:.1f}':>24}  {swaps or 'none'}"
        )


if __name__ == "__main__":
    main()
