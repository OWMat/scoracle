"""The darts tournament pipeline: ratings -> bracket simulation -> Scorito team and captain.

    uv run python scripts/darts/darts_forecast.py                       # full run, writes reports
    uv run python scripts/darts/darts_forecast.py --what-if "Luke Littler"  # if he went out?
    uv run python scripts/darts/darts_forecast.py --no-write            # look only, change nothing

Run it again whenever something changes: the draw, odds, a withdrawal or a round of results
(all entered in events/darts-2026/tournament/).
"""

import argparse
import csv
import json
import random
import shutil
import sys
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from statistics import quantiles, stdev

from event import ASSUMPTIONS_FILE, ODDS_FILE, REPORTS, RULES_FILE, STATE_FILE

from scoracle.core.db import connect
from scoracle.games.darts_manager import (
    PlayerValue,
    PointsTable,
    TeamSimulation,
    TeamTally,
    captain_advice,
    pick_team,
    player_values,
    simulate_team,
)
from scoracle.games.darts_pipeline import (
    Assumptions,
    PlayerDirectory,
    apply_market,
    bracket_results,
    build_tournament,
    categories_by_rank,
    load_assumptions,
    placeholder_draw,
    points_tables,
    real_draw,
    results_for_elo,
    rounds_from_rules,
    world_ranking,
)
from scoracle.games.rules import load_rules
from scoracle.sports.darts.backtest import load_matches
from scoracle.sports.darts.forecast import (
    MODEL_VERSION,
    MatchupModel,
    Strengths,
    current_strengths,
)
from scoracle.sports.darts.state import TournamentState, load_market, load_state
from scoracle.sports.darts.tournament import (
    KnockoutTournament,
    Round,
    RoundProbabilities,
    TournamentPath,
)

PREDICTION_LOG = REPORTS / "wc-prediction-log.csv"
# Once the team is locked, every run adds the forecast of the team's final total here, so
# the website can show how that forecast moved round by round.
TEAM_LOG_FILE = "wc-team-forecast-log.csv"
TEAM_LOG_COLUMNS = [
    "logged_at", "completed_rounds", "results_entered", "simulations",
    "mean", "p5", "p25", "p50", "p75", "p95",
]  # fmt: skip
HISTOGRAM_WIDTH = 100  # points per bin of the team-total histogram
BEFORE_FILE = "wc-bracket-before.json"


@dataclass(frozen=True)
class Setup:
    """Everything one run works with."""

    state: TournamentState
    assumptions: Assumptions
    directory: PlayerDirectory
    strengths: Strengths
    model: MatchupModel
    rounds: list[Round]
    draw: list[str]
    categories: dict[str, str]
    world_rank: dict[str, int]
    tables: dict[str, PointsTable]
    baseline: str
    captain_multiplier: dict[str, float]
    players_per_category: dict[str, int]
    last_data: date
    placeholder_draw: bool
    placeholder_categories: bool
    priced_matches: int
    live_ratings: bool

    def tournament(self, knocked_out: str | None = None) -> KnockoutTournament:
        results = bracket_results(self.state, self.directory)
        return build_tournament(
            self.draw, self.model, self.rounds, results, knocked_out, live=self.live_ratings
        )


def load_setup(
    draw_seed: int,
    state_file: Path,
    odds_file: Path,
    live_ratings: bool = False,
    rules_file: Path = RULES_FILE,
) -> Setup:
    state = load_state(state_file)
    assumptions = load_assumptions(ASSUMPTIONS_FILE)
    rules = load_rules(rules_file)
    rounds = rounds_from_rules(rules)

    con = connect()
    directory = PlayerDirectory(con, state.aliases)
    world_rank = world_ranking(con)
    matches = load_matches(con)
    con.close()

    last_data = max(m.played_on for m in matches)
    matches = matches + results_for_elo(state, directory, matches)
    strengths = current_strengths(matches, on=max(date.today(), state.tournament_start))

    draw = real_draw(state, directory)
    is_placeholder = draw is None
    if draw is None:
        draw = placeholder_draw(world_rank, random.Random(draw_seed))
    if state.categories is None:
        categories = categories_by_rank(draw, world_rank, assumptions.category_by_rank)
    else:
        categories = {directory.id_of(name): cat for name, cat in state.categories.items()}

    market = load_market(odds_file)
    model = apply_market(MatchupModel(strengths), market, rounds, directory, state.market_weight)
    tables, baseline = points_tables(rules, assumptions)
    per_category = rules.get("players_per_category")
    if None in per_category.values():  # D-F not published yet
        per_category = assumptions.players_per_category
    return Setup(
        state=state,
        assumptions=assumptions,
        directory=directory,
        strengths=strengths,
        model=model,
        rounds=rounds,
        draw=draw,
        categories=categories,
        world_rank=world_rank,
        tables=tables,
        baseline=baseline,
        captain_multiplier=rules.get("captain_multiplier"),
        players_per_category=per_category,
        last_data=last_data,
        placeholder_draw=is_placeholder,
        placeholder_categories=state.categories is None,
        priced_matches=sum(len(prices) for prices in market.values()),
        live_ratings=live_ratings,
    )


def choose_team(setup: Setup, values: list[PlayerValue]) -> list[PlayerValue]:
    """Our entered team if there is one, otherwise the best team for these values."""
    if setup.state.my_team is None:
        return pick_team(values, setup.players_per_category)
    mine = {setup.directory.id_of(name) for name in setup.state.my_team}
    return [v for v in values if v.player in mine]


def count_wins(paths: Iterator[TournamentPath], wins: Counter) -> Iterator[TournamentPath]:
    """Pass simulated tournaments through while counting (player, round index) wins."""
    for path in paths:
        for r, played in enumerate(path):
            for winner, _ in played:
                wins[(winner, r)] += 1
        yield path


def largest_gap(
    exact: RoundProbabilities, wins: Counter, rounds: list[Round], n_simulations: int
) -> float:
    """Biggest difference between a simulated and an exact probability (sanity check)."""
    return max(
        abs(exact[player][rnd.name] - wins[(player, r)] / n_simulations)
        for player in exact
        for r, rnd in enumerate(rounds)
    )


def simulated_probabilities(
    tournament: KnockoutTournament, rounds: list[Round], n: int, seed: int
) -> RoundProbabilities:
    """Chance to win each round, counted over simulated tournaments."""
    wins: Counter = Counter()
    for _ in count_wins(tournament.simulate_paths(n, seed), wins):
        pass
    return {
        player: {rnd.name: wins[(player, r)] / n for r, rnd in enumerate(rounds)}
        for player in tournament.draw
    }


def next_round_index(tournament: KnockoutTournament) -> int | None:
    fixtures = tournament.fixtures()
    return min(r for r, _, _ in fixtures) if fixtures else None


def next_round_captains(setup: Setup, tournament: KnockoutTournament, team: list[PlayerValue]):
    """Captain ranking for the first round that still has open matches."""
    r = next_round_index(tournament)
    if r is None:
        return None, []
    chances = {}
    for round_index, a, b in tournament.fixtures():
        if round_index == r:
            chances[a] = tournament.win_probability(a, b, r)
            chances[b] = 1.0 - chances[a]
    rnd = setup.rounds[r].name
    table = setup.tables[setup.baseline]
    return rnd, captain_advice(team, chances, table[rnd], setup.captain_multiplier[rnd])


def draw_sensitivity(setup: Setup, n_draws: int, seed: int) -> Counter:
    """How often is each player picked when the unknown draw comes out differently?"""
    picked: Counter = Counter()
    rng = random.Random(seed)
    for _ in range(n_draws):
        draw = placeholder_draw(setup.world_rank, rng)
        probs = build_tournament(draw, setup.model, setup.rounds).exact()
        values = player_values(probs, setup.categories, setup.tables[setup.baseline])
        picked.update(v.player for v in pick_team(values, setup.players_per_category))
    return picked


# --- report -------------------------------------------------------------------------------


def pct(p: float) -> str:
    return f"{p:.0%}" if p >= 0.095 else f"{p:.1%}"


def status_lines(setup: Setup) -> list[str]:
    def flag(is_placeholder: bool, real: str, stand_in: str) -> str:
        return f"**placeholder** ({stand_in})" if is_placeholder else real

    odds = f"{setup.priced_matches} matches priced, market weight {setup.state.market_weight}"
    return [
        "| Input | Status |",
        "|---|---|",
        f"| Ratings | {MODEL_VERSION}, results up to {setup.last_data}, rated on "
        f"{setup.strengths.on} |",
        f"| Draw | {flag(setup.placeholder_draw, 'real draw', 'top 128 Order of Merit, random')} |",
        f"| Categories | {flag(setup.placeholder_categories, 'Scorito', 'by ranking')} |",
        f"| Points table | {flag(len(setup.tables) > 1, 'Scorito', 'scenarios')} |",
        f"| Bookmaker odds | {odds if setup.priced_matches else 'none yet: model only'} |",
        f"| Results entered | {len(setup.state.results)} matches |",
        f"| Team | {'entered (locked)' if setup.state.my_team else 'proposed by the model'} |",
    ]


def favourites_table(setup: Setup, probs: RoundProbabilities, top: int = 12) -> list[str]:
    final = setup.rounds[-1].name
    best = sorted(probs, key=lambda p: -probs[p][final])[:top]
    header = " | ".join(f"wins {rnd.name}" for rnd in setup.rounds)
    lines = [
        f"| Player | Cat | Elo | {header} |",
        "|---|---|---:|" + "---:|" * len(setup.rounds),
    ]
    for p in best:
        cells = " | ".join(pct(probs[p][rnd.name]) for rnd in setup.rounds)
        lines.append(
            f"| {setup.directory.name_of(p)} | {setup.categories.get(p, '–')} | "
            f"{setup.strengths.elo_of(p):.0f} | {cells} |"
        )
    return lines


def team_table(setup: Setup, team: list[PlayerValue], probs: RoundProbabilities) -> list[str]:
    # Winning round 4 means reaching the quarter-finals.
    first, last_16 = setup.rounds[0].name, setup.rounds[3].name
    lines = [
        f"| Cat | Player | World | Elo | wins {first} | wins {last_16} | Exp. points |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for v in sorted(team, key=lambda v: (v.category, -v.expected_points)):
        lines.append(
            f"| {v.category} | {setup.directory.name_of(v.player)} | "
            f"{setup.world_rank.get(v.player, '–')} | {setup.strengths.elo_of(v.player):.0f} | "
            f"{pct(probs[v.player][first])} | {pct(probs[v.player][last_16])} | "
            f"{v.expected_points:.1f} |"
        )
    return lines


def captain_lines(setup: Setup, sim: TeamSimulation, n: int, rnd: str | None, options) -> list[str]:
    lines = []
    if rnd:
        lines += [
            f"**Next round ({rnd}), best captain first:**",
            "",
            "| Player | Cat | Win chance | Expected points as captain |",
            "|---|---|---:|---:|",
        ]
        cats = setup.categories
        for o in options[:6]:
            lines.append(
                f"| {setup.directory.name_of(o.player)} | {cats[o.player]} | "
                f"{pct(o.win_probability)} | {o.expected_captain_points:.1f} |"
            )
        lines.append("")
    lines += [
        "**Later rounds (from the simulation):** who is most often the best captain, and "
        "what the captain adds on average.",
        "",
        "| Round | Most likely captains | Avg. extra points |",
        "|---|---|---:|",
    ]
    for r in setup.rounds:
        common = ", ".join(
            f"{setup.directory.name_of(p)} ({count / n:.0%})"
            for p, count in sim.captain_picks[r.name].most_common(3)
        )
        lines.append(f"| {r.name} | {common or '–'} | {sim.mean_captain_bonus[r.name]:.1f} |")
    return lines


def sensitivity_lines(
    setup: Setup,
    teams: dict[str, list[PlayerValue]],
    values: dict[str, list[PlayerValue]],
    sims: dict[str, TeamSimulation],
) -> list[str]:
    base_team = {v.player for v in teams[setup.baseline]}
    lines = [
        "| Points table | Same picks as baseline | Team total (avg) | 10%–90% range | "
        "Baseline team scores | Captain share |",
        "|---|---:|---:|---|---:|---:|",
    ]
    for name, team in teams.items():
        sim = sims[name]
        worth = {v.player: v.expected_points for v in values[name]}
        own = sum(v.expected_points for v in team)
        base_here = sum(worth[p] for p in base_team)
        same = len(base_team & {v.player for v in team})
        label = f"**{name}** (baseline)" if name == setup.baseline else name
        lines.append(
            f"| {label} | {same}/{len(team)} | {sim.mean_total:.0f} | "
            f"{sim.percentile(10):.0f}–{sim.percentile(90):.0f} | {base_here / own:.1%} | "
            f"{1 - sim.mean_base / sim.mean_total:.0%} |"
        )
    lines += [
        "",
        "*Baseline team scores*: expected points (without captain) of the baseline team under "
        "that table, as a share of the best team for that table. 100% = the table doesn't "
        "matter for the picks.",
        "",
        "Players picked under some tables but not all:",
        "",
        "| Player | Cat | " + " | ".join(teams) + " |",
        "|---|---|" + ":-:|" * len(teams),
    ]
    in_team = {name: {v.player for v in team} for name, team in teams.items()}
    everyone = set().union(*in_team.values())
    swing = [p for p in everyone if not all(p in members for members in in_team.values())]
    for p in sorted(swing, key=lambda p: (setup.categories[p], setup.directory.name_of(p))):
        marks = " | ".join("✔" if p in in_team[name] else "" for name in teams)
        lines.append(f"| {setup.directory.name_of(p)} | {setup.categories[p]} | {marks} |")
    if not swing:
        lines.append("| *(none: the same 20 under every table)* | | " + " | " * len(teams))
    return lines


def what_if_lines(
    setup: Setup,
    team: dict[str, str],
    baseline_sim: TeamSimulation,
    players: list[str],
    n: int,
    seed: int,
) -> list[str]:
    table = setup.tables[setup.baseline]
    noise = stdev(baseline_sim.totals) / n**0.5
    lines = [
        f"Team average now: **{baseline_sim.mean_total:.0f}** points "
        f"(simulation noise about ±{2 * noise:.0f}).",
        "",
        "The change counts everything: the player's own lost points, but also teammates in "
        "the same part of the bracket who now get an easier path. With low categories paying "
        "far more per win, it can even be positive.",
        "",
        "| If this player loses their next match | Team average | Change | "
        "Most likely captains in that round |",
        "|---|---:|---:|---|",
    ]
    for player in players:
        tournament = setup.tournament(knocked_out=player)
        sim = simulate_team(
            tournament, team, table, setup.captain_multiplier, n, seed,
            chosen=chosen_captains(setup),
        )  # fmt: skip
        wins = sum(
            1 for res in bracket_results(setup.state, setup.directory) if res.winner == player
        )
        rnd = setup.rounds[min(wins, len(setup.rounds) - 1)].name
        captains = ", ".join(
            f"{setup.directory.name_of(p)} ({count / n:.0%})"
            for p, count in sim.captain_picks[rnd].most_common(2)
        )
        change = sim.mean_total - baseline_sim.mean_total
        lines.append(
            f"| {setup.directory.name_of(player)} ({team.get(player, 'not in team')}) | "
            f"{sim.mean_total:.0f} | {change:+.0f} ({change / baseline_sim.mean_total:+.0%}) | "
            f"{captains} |"
        )
    return lines


def write_player_csv(
    setup: Setup,
    probs: RoundProbabilities,
    values: dict[str, list[PlayerValue]],
    teams,
    reports: Path,
) -> None:
    worth = {name: {v.player: v.expected_points for v in vals} for name, vals in values.items()}
    in_team = {name: {v.player for v in team} for name, team in teams.items()}
    # Points already earned (baseline table), so "still to come" can be shown separately.
    earned: Counter = Counter()
    for res in bracket_results(setup.state, setup.directory):
        if res.winner in setup.categories:
            earned[res.winner] += setup.tables[setup.baseline][res.round][
                setup.categories[res.winner]
            ]
    with (reports / "wc-player-forecast.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            ["player", "category", "world_rank", "elo", "outsider"]
            + [f"p_win_{rnd.name}" for rnd in setup.rounds]
            + [f"points_{name}" for name in values]
            + [f"picked_{name}" for name in values]
            + ["points_earned", "points_to_come"]
        )
        for p in sorted(setup.draw, key=lambda p: -worth[setup.baseline].get(p, 0.0)):
            writer.writerow(
                [
                    setup.directory.name_of(p),
                    setup.categories.get(p, ""),
                    setup.world_rank.get(p, ""),
                    round(setup.strengths.elo_of(p)),
                    int(setup.strengths.is_outsider(p)),
                ]
                + [round(probs[p][rnd.name], 4) for rnd in setup.rounds]
                + [round(worth[name].get(p, 0.0), 2) for name in values]
                + [int(p in in_team[name]) for name in values]
                + [earned[p], round(worth[setup.baseline].get(p, 0.0) - earned[p], 2)]
            )


PREDICTION_COLUMNS = [
    "logged_at",
    "model",
    "round",
    "player_a",
    "player_b",
    "p_a",  # the forecast: P(player_a wins), model and market blended where there is a price
    "from_odds",  # 1 = the match had a bookmaker price
    "market_weight",
    "p_model",  # the model's part of the blend (equal to p_a without a price)
    "p_market",  # the market's part (empty without a price)
]


def prediction_rows(setup: Setup, tournament: KnockoutTournament, now: datetime) -> list[list]:
    """One row per match whose players are known: the forecast and, for a priced match, the
    model's and the market's probability it was blended from, so the review can score each
    of them and the blend at any other weight."""
    rows = []
    for r, a, b in tournament.fixtures():
        p_a = tournament.win_probability(a, b, r)
        parts = setup.model.blend_parts(a, b)
        p_model, p_market = parts if parts else (p_a, None)
        rows.append(
            [
                now.isoformat(timespec="minutes"),
                MODEL_VERSION,
                setup.rounds[r].name,
                setup.directory.name_of(a),
                setup.directory.name_of(b),
                round(p_a, 4),
                int(parts is not None),
                setup.state.market_weight,
                round(p_model, 4),
                "" if p_market is None else round(p_market, 4),
            ]
        )
    return rows


def chosen_captains(setup: Setup) -> dict[str, str]:
    """The captains I actually set (round -> player id), from `captains` in state.yaml."""
    return {rnd: setup.directory.id_of(name) for rnd, name in setup.state.captains.items()}


def completed_rounds(setup: Setup) -> int:
    """How many rounds, from the first, have all their matches entered."""
    per_round = Counter(m.round for m in setup.state.results)
    done, matches = 0, len(setup.draw) // 2
    for rnd in setup.rounds:
        if per_round[rnd.name] < matches:
            break
        done, matches = done + 1, matches // 2
    return done


def log_team_forecast(setup: Setup, sim: TeamSimulation, now: datetime, reports: Path) -> None:
    """Append the forecast of my team's final total (the points so far included)."""
    path = reports / TEAM_LOG_FILE
    is_new = not path.exists()
    with path.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        if is_new:
            writer.writerow(TEAM_LOG_COLUMNS)
        writer.writerow(
            [
                now.isoformat(timespec="minutes"),
                completed_rounds(setup),
                len(setup.state.results),
                len(sim.totals),
                round(sim.mean_total, 1),
                *(round(sim.percentile(pct), 1) for pct in (5, 25, 50, 75, 95)),
            ]
        )


def log_predictions(setup: Setup, tournament: KnockoutTournament, now: datetime) -> int:
    """Append a forecast for every match whose players are known. Only for a real draw."""
    rows = prediction_rows(setup, tournament, now)
    is_new = not PREDICTION_LOG.exists()
    with PREDICTION_LOG.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        if is_new:
            writer.writerow(PREDICTION_COLUMNS)
        writer.writerows(rows)
    return len(rows)


def write_bracket_json(
    setup: Setup,
    probs: RoundProbabilities,
    team: list[PlayerValue],
    sim: TeamSimulation,
    n_simulations: int,
    now: datetime,
    reports: Path,
) -> None:
    """Everything the website needs, in one file: the draw in bracket order, results, our
    team and captains, each player's chances, and how the team's total is distributed over
    the simulated tournaments."""
    in_team = {v.player for v in team}
    start, counts = sim.histogram(HISTOGRAM_WIDTH)
    bracket = {
        "generated_at": now.isoformat(timespec="minutes"),
        "model_version": MODEL_VERSION,
        "placeholder_draw": setup.placeholder_draw,
        "placeholder_categories": setup.placeholder_categories,
        "points_table": setup.baseline,
        "team_locked": setup.state.my_team is not None,
        "priced_matches": setup.priced_matches,
        "market_weight": setup.state.market_weight,
        "rounds": [
            {"name": rnd.name, "sets_to_win": rnd.format.sets_to_win} for rnd in setup.rounds
        ],
        "points": setup.tables[setup.baseline],
        "captain_multiplier": setup.captain_multiplier,
        "captains": setup.state.captains,
        # The team's total over the simulated tournaments: the 1st to the 99th percentile,
        # and per round what the captain adds on average.
        "team_forecast": {
            "simulations": n_simulations,
            "mean_total": round(sim.mean_total, 1),
            "mean_base": round(sim.mean_base, 1),
            "captain_bonus": {r: round(v, 1) for r, v in sim.mean_captain_bonus.items()},
            "percentiles": [round(value, 1) for value in quantiles(sim.totals, n=100)],
            "histogram": {"start": start, "width": HISTOGRAM_WIDTH, "counts": counts},
        },
        "players": [
            {
                "name": setup.directory.name_of(p),
                "category": setup.categories.get(p, ""),
                "world_rank": setup.world_rank.get(p),
                "elo": round(setup.strengths.elo_of(p)),
                "in_team": p in in_team,
                "little_data": setup.strengths.is_outsider(p),
                "chances": {rnd.name: round(probs[p][rnd.name], 4) for rnd in setup.rounds},
            }
            for p in setup.draw
        ],
        "results": [
            {
                "round": m.round,
                "winner": setup.directory.name_of(setup.directory.id_of(m.winner)),
                "loser": setup.directory.name_of(setup.directory.id_of(m.loser)),
                "score": m.score,
                "walkover": m.walkover,
            }
            for m in setup.state.results
        ],
    }
    (reports / "wc-bracket.json").write_text(
        json.dumps(bracket, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--simulations", type=int, default=100_000)
    parser.add_argument("--seed", type=int, default=2026, help="for reproducible simulations")
    parser.add_argument("--draws", type=int, default=25, help="random draws to test (no draw yet)")
    parser.add_argument("--what-if", action="append", default=[], metavar="PLAYER")
    parser.add_argument("--state", type=Path, default=STATE_FILE, help="another state file")
    parser.add_argument("--odds", type=Path, default=ODDS_FILE, help="another odds file")
    parser.add_argument("--rules", type=Path, default=RULES_FILE, help="another rules file")
    parser.add_argument("--export-draw", action="store_true", help="print the draw as YAML")
    parser.add_argument(
        "--fixed-ratings",
        action="store_true",
        help="keep ratings fixed during a simulated tournament (fast, exact chances)",
    )
    parser.add_argument("--out", type=Path, help="write the reports to this folder instead")
    parser.add_argument("--no-write", action="store_true", help="print only, write no files")
    args = parser.parse_args()
    n, now = args.simulations, datetime.now().astimezone()

    setup = load_setup(args.seed, args.state, args.odds, not args.fixed_ratings, args.rules)
    if args.export_draw:  # e.g. to rehearse with the placeholder draw in a copy of the state
        print("draw:")
        print("\n".join(f"  - {setup.directory.name_of(p)}" for p in setup.draw))
        return
    rehearsal = (args.state, args.odds, args.rules) != (STATE_FILE, ODDS_FILE, RULES_FILE)
    tournament = setup.tournament()
    exact = tournament.exact()  # always with fixed ratings
    if setup.live_ratings:
        # Ratings move inside each simulated tournament, so chances have to be counted.
        probs = simulated_probabilities(tournament, setup.rounds, n, args.seed)
    else:
        probs = exact
    values = {name: player_values(probs, setup.categories, t) for name, t in setup.tables.items()}
    teams = {name: choose_team(setup, vals) for name, vals in values.items()}

    # One set of simulated tournaments scores every team (same seed as above: the same ones).
    wins: Counter = Counter()
    tallies = {
        name: TeamTally(
            tournament,
            {v.player: v.category for v in team},
            setup.tables[name],
            setup.captain_multiplier,
            chosen_captains(setup),
        )
        for name, team in teams.items()
    }
    for path in count_wins(tournament.simulate_paths(n, args.seed), wins):
        for tally in tallies.values():
            tally.add(path)
    sims = {name: tally.result() for name, tally in tallies.items()}
    team = teams[setup.baseline]
    members = {v.player: v.category for v in team}
    sim = sims[setup.baseline]
    gap = largest_gap(exact, wins, setup.rounds, n)
    final = setup.rounds[-1].name
    favourite = max(exact, key=lambda p: exact[p][final])
    captain_round, options = next_round_captains(setup, tournament, team)

    what_if = [setup.directory.id_of(name) for name in args.what_if]
    if not what_if:  # default: the three team players we expect most from
        alive = [v for v in team if probs[v.player][setup.rounds[-1].name] > 0]
        what_if = [v.player for v in sorted(alive, key=lambda v: -v.expected_points)[:3]]

    report = [
        "# World Championship forecast",
        "",
        f"Generated {now:%a %d %b %Y, %H:%M} (Dutch time) by `scripts/darts/darts_forecast.py`. "
        f"{n:,} simulated tournaments; "
        + (
            "ratings move during each simulated tournament, so a player on a run gets "
            "stronger ([experiment 014]"
            "(../experiments/014-ratings-move-during-tournament/README.md)). "
            f"With fixed ratings {setup.directory.name_of(favourite)} would win the title in "
            f"{exact[favourite][final]:.1%} (exact calculation); here "
            f"{probs[favourite][final]:.1%}."
            if setup.live_ratings
            else f"largest difference with the exact calculation: {gap:.1%}."
        ),
        "",
        *status_lines(setup),
        "",
        "## Title favourites",
        "",
        *favourites_table(setup, probs),
        "",
        f"## Scorito team (points table: {setup.baseline})",
        "",
        *team_table(setup, team, probs),
        "",
        f"Team total over {n:,} simulated tournaments: **{sim.mean_total:.0f}** on average "
        f"({sim.mean_base:.0f} from wins + {sim.mean_total - sim.mean_base:.0f} from the "
        f"captain); 10% of tournaments end below {sim.percentile(10):.0f}, 10% above "
        f"{sim.percentile(90):.0f}.",
        "",
        "## Captain",
        "",
        *captain_lines(setup, sim, n, captain_round, options),
        "",
        "## What if a key player goes out?",
        "",
        *what_if_lines(setup, members, sim, what_if, n, args.seed),
    ]
    if len(setup.tables) > 1:
        report += [
            "",
            "## Sensitivity: points tables",
            "",
            "The real table isn't published yet. Each row picks the best team for one "
            "candidate table.",
            "",
            *sensitivity_lines(setup, teams, values, sims),
        ]
    if setup.placeholder_draw and args.draws:
        picked = draw_sensitivity(setup, args.draws, args.seed + 1)
        stable = sum(1 for count in picked.values() if count >= 0.8 * args.draws)
        report += [
            "",
            "## Sensitivity: the draw",
            "",
            f"The draw isn't known either. Over {args.draws} random draws, **{stable} of "
            f"{len(team)}** team places go to the same player in at least 80% of the draws. "
            "Most often picked:",
            "",
            "| Player | Cat | Picked in |",
            "|---|---|---:|",
        ]
        ranked = sorted(picked.items(), key=lambda kv: (setup.categories[kv[0]], -kv[1]))
        report += [
            f"| {setup.directory.name_of(p)} | {setup.categories[p]} | {count / args.draws:.0%} |"
            for p, count in ranked
            if count >= 0.25 * args.draws
        ]
    if setup.directory.unknown:
        report += [
            "",
            "## Players without data",
            "",
            "Not found in the match data; rated as a typical outsider: "
            + ", ".join(sorted(setup.directory.unknown))
            + ".",
        ]

    print("\n".join(report))
    # A rehearsal never touches the real reports or the prediction log; with --out it
    # writes its reports to another folder instead.
    if args.no_write or (rehearsal and args.out is None):
        return
    reports = args.out or REPORTS
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "wc-forecast.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    write_player_csv(setup, probs, values, teams, reports)
    write_bracket_json(setup, probs, team, sim, n, now, reports)
    if setup.state.my_team is not None and not setup.placeholder_draw:
        log_team_forecast(setup, sim, now, reports)
    if not setup.state.results:
        # The forecast before the first match: once results come in, this copy is
        # no longer overwritten, and the website shows it next to what happened.
        shutil.copyfile(reports / "wc-bracket.json", reports / BEFORE_FILE)
    logged = 0
    if not rehearsal and not setup.placeholder_draw:
        logged = log_predictions(setup, tournament, now)
    print(f"\nWrote reports to {reports} ({logged} predictions logged)")


if __name__ == "__main__":
    main()
