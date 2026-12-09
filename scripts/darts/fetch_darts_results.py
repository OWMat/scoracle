"""Read the World Championship draw and results from Wikipedia.

    uv run python scripts/darts/fetch_darts_results.py            # add new results to results.csv
    uv run python scripts/darts/fetch_darts_results.py --dry-run  # show what would be added
    uv run python scripts/darts/fetch_darts_results.py --draw     # print the draw for state.yaml

The tournament's Wikipedia page holds the whole bracket; volunteers usually add scores within
hours of a session. Every result read there must fit our own draw and the round's format
before it is saved; if anything is off, nothing is saved and the problem is listed.
Missing or late results can always be typed with scripts/darts/darts_result.py.
Afterwards: scripts/darts/darts_forecast.py.
"""

import argparse
import sys
from datetime import date
from pathlib import Path

from event import RULES_FILE, STATE_FILE

from scoracle.core.db import connect
from scoracle.games.darts_pipeline import (
    PlayerDirectory,
    bracket_only,
    bracket_results,
    real_draw,
    rounds_from_rules,
)
from scoracle.games.rules import load_rules
from scoracle.sources.wikipedia import WORLD_CHAMPIONSHIP_PAGE, fetch_wikitext, parse_brackets
from scoracle.sports.darts.state import PlayedMatch, append_results, load_state, results_file
from scoracle.sports.darts.tournament import Result


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--page", default=WORLD_CHAMPIONSHIP_PAGE, help="Wikipedia page title")
    parser.add_argument("--draw", action="store_true", help="print the draw as YAML and stop")
    parser.add_argument("--date", type=date.fromisoformat, default=date.today())
    parser.add_argument("--dry-run", action="store_true", help="save nothing")
    parser.add_argument("--state", type=Path, default=STATE_FILE)
    args = parser.parse_args()

    page_draw, page_matches = parse_brackets(fetch_wikitext(args.page))
    state = load_state(args.state)
    con = connect()
    directory = PlayerDirectory(con, state.aliases)
    con.close()

    if args.draw:
        if len(page_draw) != 128 or len(set(page_draw)) != 128:
            sys.exit(f"The page lists {len(set(page_draw))} players in the draw, not 128 yet.")
        print("draw:")
        print("\n".join(f"  - {directory.name_of(directory.id_of(name))}" for name in page_draw))
        if directory.unknown:
            print("# not in our database (new players, or check the spelling):", file=sys.stderr)
            print("#   " + ", ".join(sorted(directory.unknown)), file=sys.stderr)
        return

    draw = real_draw(state, directory)
    if draw is None:
        sys.exit("There is no draw in the state file yet. Get it with --draw first.")
    rounds = rounds_from_rules(load_rules(RULES_FILE))
    sets_needed = {rnd.name: rnd.format.sets_to_win for rnd in rounds}
    order = {rnd.name: i for i, rnd in enumerate(rounds)}
    known = bracket_results(state, directory)
    known_winner = {(r.round, frozenset((r.winner, r.loser))): r.winner for r in known}

    new, problems = [], []
    for m in sorted(page_matches, key=lambda m: order[m.round]):
        if m.winner is None:
            continue
        winner, loser = directory.id_of(m.winner), directory.id_of(m.loser)
        label = f"{m.round} {m.winner} beat {m.loser}"
        already = known_winner.get((m.round, frozenset((winner, loser))))
        if already is not None:
            if already != winner:
                problems.append(f"{label}: our results say the opposite")
            continue
        score = None if m.walkover_for else f"{max(m.sets_1, m.sets_2)}-{min(m.sets_1, m.sets_2)}"
        if score and max(m.sets_1, m.sets_2) != sets_needed[m.round]:
            problems.append(f"{label} {score}: {m.round} is first to {sets_needed[m.round]} sets")
            continue
        try:
            bracket_only(draw, rounds, [*known, Result(m.round, winner, loser)])
        except ValueError as error:
            problems.append(f"{label}: {error}")
            continue
        known.append(Result(m.round, winner, loser))
        new.append(
            PlayedMatch(
                round=m.round,
                winner=directory.name_of(winner),
                loser=directory.name_of(loser),
                score=score,
                played_on=args.date,
                walkover=score is None,
            )
        )

    for m in new:
        print(f"new    {m.round:<3} {m.winner} beat {m.loser} ({m.score or 'walkover'})")
    if problems:
        print("\nNot accepted (nothing saved; check the page, or enter by hand):")
        print("\n".join(f"  {problem}" for problem in problems))
        sys.exit(1)
    if new and not args.dry_run:
        append_results(results_file(args.state), new)
    verb = "Would save" if args.dry_run else "Saved"
    left = len(bracket_only(draw, rounds, known).fixtures())
    print(f"{verb} {len(new)} new results from Wikipedia ('{args.page}'); {left} open matches.")


if __name__ == "__main__":
    main()
