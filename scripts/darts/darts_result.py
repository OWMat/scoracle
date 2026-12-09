"""Enter World Championship results quickly and safely.

    uv run python scripts/darts/darts_result.py "Littler 3-1 White" "Humphries 3-0 Burton"
    uv run python scripts/darts/darts_result.py "Price wo Lukeman"         # walkover: Price on
    uv run python scripts/darts/darts_result.py --list                     # matches still to play

A surname is enough: each result is matched to the one open match in the draw with those two
players, which also gives the round. The player with more sets is the winner, whichever
side they are typed on. Nothing is written unless every result fits the bracket.
Results go to events/darts-2026/tournament/results.csv; then run scripts/darts/darts_forecast.py.
"""

import argparse
import re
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
from scoracle.sports.darts.state import PlayedMatch, append_results, load_state, results_file
from scoracle.sports.darts.tournament import Result

SCORED = re.compile(r"^(?P<a>.+?)\s+(?P<sets_a>\d+)\s*-\s*(?P<sets_b>\d+)\s+(?P<b>.+)$")
WALKOVER = re.compile(r"^(?P<a>.+?)\s+wo\s+(?P<b>.+)$", re.IGNORECASE)


class EntryError(Exception):
    """A typed result can't be matched to the draw."""


def parse_entry(text: str) -> tuple[str, str, str | None]:
    """'Littler 3-1 White' -> (winner fragment, loser fragment, '3-1'); walkover: score None."""
    if match := SCORED.match(text.strip()):
        sets_a, sets_b = int(match["sets_a"]), int(match["sets_b"])
        if sets_a == sets_b:
            raise EntryError(f"'{text}': a match can't end level")
        winner, loser = (match["a"], match["b"]) if sets_a > sets_b else (match["b"], match["a"])
        return winner, loser, f"{max(sets_a, sets_b)}-{min(sets_a, sets_b)}"
    if match := WALKOVER.match(text.strip()):
        return match["a"], match["b"], None
    raise EntryError(f"'{text}': expected something like \"Littler 3-1 White\"")


def find_match(
    winner: str, loser: str, fixtures: list[tuple[int, str, str]], directory: PlayerDirectory
) -> tuple[int, str, str]:
    """The open match with these two players, as (round index, winner id, loser id)."""
    found = []
    for round_index, a, b in fixtures:
        for first, second in ((a, b), (b, a)):
            if directory.matching(winner, [first]) and directory.matching(loser, [second]):
                found.append((round_index, first, second))
    if len(found) == 1:
        return found[0]
    problem = "no open match" if not found else "more than one open match"
    raise EntryError(f"{problem} for '{winner}' against '{loser}' (try --list, or a fuller name)")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("results", nargs="*", help='e.g. "Littler 3-1 White"')
    parser.add_argument("--date", type=date.fromisoformat, default=date.today())
    parser.add_argument("--list", action="store_true", help="show the matches still to play")
    parser.add_argument("--state", type=Path, default=STATE_FILE)
    args = parser.parse_args()

    state = load_state(args.state)
    con = connect()
    directory = PlayerDirectory(con, state.aliases)
    con.close()
    draw = real_draw(state, directory)
    if draw is None:
        sys.exit("There is no draw in the state file yet: results can't be checked against it.")
    rounds = rounds_from_rules(load_rules(RULES_FILE))
    known = bracket_results(state, directory)

    if args.list or not args.results:
        for round_index, a, b in bracket_only(draw, rounds, known).fixtures():
            print(f"{rounds[round_index].name:<3} {directory.name_of(a)} v {directory.name_of(b)}")
        return

    new: list[PlayedMatch] = []
    try:
        for text in args.results:
            winner, loser, score = parse_entry(text)
            fixtures = bracket_only(draw, rounds, known).fixtures()
            round_index, winner_id, loser_id = find_match(winner, loser, fixtures, directory)
            rnd = rounds[round_index]
            if score and int(score.split("-")[0]) != rnd.format.sets_to_win:
                raise EntryError(
                    f"'{text}': {rnd.name} is first to {rnd.format.sets_to_win} sets, not {score}"
                )
            known.append(Result(rnd.name, winner_id, loser_id))
            new.append(
                PlayedMatch(
                    round=rnd.name,
                    winner=directory.name_of(winner_id),
                    loser=directory.name_of(loser_id),
                    score=score,
                    played_on=args.date,
                    walkover=score is None,
                )
            )
    except EntryError as error:
        sys.exit(f"Nothing saved. {error}")

    append_results(results_file(args.state), new)
    for m in new:
        how = "walkover" if m.walkover else m.score
        print(f"saved  {m.round:<3} {m.winner} beat {m.loser} ({how})")
    left = len(bracket_only(draw, rounds, known).fixtures())
    print(f"{left} matches with known players still to play. Next: scripts/darts/darts_forecast.py")


if __name__ == "__main__":
    main()
