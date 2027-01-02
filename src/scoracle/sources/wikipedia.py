"""Wikipedia adapter: the World Championship draw and results from the tournament's page.

The page "<year> PDC World Darts Championship" holds the whole bracket in a regular form:
eight 16-player sections (rounds 1-4) and one 8-player bracket (quarter-finals to final),
each line like

    | RD1-team01 = {{#invoke:DartsRankings|PDCFlag|Luke Littler|avg=101.54}}
    | RD1-score01 = 3

Volunteers usually fill in scores within hours of a session. Text on Wikipedia is licensed
CC BY-SA; we only read facts (who played whom, the score) and say where they came from.
Anyone can edit the page, so nothing read here is trusted blindly: every result still has to
fit our own bracket before it is saved (see scripts/darts/fetch_darts_results.py).

Verified on 2026-11-10 against the finished 2025/26 edition: 128 players, 127 results.
"""

import re
import urllib.parse
import urllib.request
from dataclasses import dataclass

RAW_URL = "https://en.wikipedia.org/w/index.php"
USER_AGENT = "darts-results-reader/0.1 (personal, a few requests per day)"
WORLD_CHAMPIONSHIP_PAGE = "2027 PDC World Darts Championship"  # the 2026/27 edition

# Round names per bracket size: the sections play rounds 1-4, the finals bracket the rest.
SECTION_ROUNDS = {1: "R1", 2: "R2", 3: "R3", 4: "R4"}
FINALS_ROUNDS = {1: "QF", 2: "SF", 3: "F"}
# Editors use both spellings: {{#invoke:bracket|8TeamBracket and the plain {{8TeamBracket.
BRACKET = re.compile(r"\{\{(?:#invoke:[Bb]racket\|)?(\d+)TeamBracket")
# Spaces and tabs only around the value: an empty score must not swallow the next line.
FIELD = re.compile(r"^\|[ \t]*RD(\d)-(team|score)(\d+)[ \t]*=[ \t]*(.*?)[ \t]*$", re.MULTILINE)


class PageFormatError(Exception):
    """The page doesn't have the bracket layout this reader expects."""


@dataclass(frozen=True)
class BracketMatch:
    round: str
    player_1: str
    player_2: str
    sets_1: int | None  # None = not played yet, or a walkover
    sets_2: int | None
    walkover_for: int | None = None  # 1 or 2: that player advanced without playing

    @property
    def played(self) -> bool:
        return self.sets_1 is not None and self.sets_2 is not None and self.sets_1 != self.sets_2

    @property
    def winner(self) -> str | None:
        """The player who advanced, or None while the match is open."""
        if self.walkover_for:
            return self.player_1 if self.walkover_for == 1 else self.player_2
        if not self.played:
            return None
        return self.player_1 if self.sets_1 > self.sets_2 else self.player_2

    @property
    def loser(self) -> str | None:
        if self.winner is None:
            return None
        return self.player_2 if self.winner == self.player_1 else self.player_1


def fetch_wikitext(title: str = WORLD_CHAMPIONSHIP_PAGE) -> str:
    """The page's source text (one request, no key needed)."""
    query = urllib.parse.urlencode({"title": title, "action": "raw"})
    request = urllib.request.Request(f"{RAW_URL}?{query}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8")


def player_name(cell: str) -> str:
    """The player's name from a bracket cell, whatever markup surrounds it.

    '{{#invoke:DartsRankings|PDCFlag|Luke Littler|avg=101.54}}' -> 'Luke Littler'
    '{{PDCFlag|txt=Dawid Herberg|flag=POL|avg=}}'                 -> 'Dawid Herberg'
    "'''[[Gian van Veen (darts player)|Gian van Veen]]'''"      -> 'Gian van Veen'
    """
    if match := re.search(r"PDCFlag\|(?:txt=)?([^|}]+)", cell):
        return match[1].strip()
    if match := re.search(r"\[\[(?:[^\]|]*\|)?([^\]]+)\]\]", cell):
        return match[1].strip()
    text = re.sub(r"\{\{[^}]*\}\}|'''?|<[^>]+>|&nbsp;", " ", cell)
    return " ".join(text.split())


def sets_won(cell: str) -> int | None:
    digits = re.sub(r"'''?", "", cell).strip()
    return int(digits) if digits.isdigit() else None


def parse_brackets(wikitext: str) -> tuple[list[str], list[BracketMatch]]:
    """The draw (player names in bracket order) and every match on the page.

    Sections are read in page order, which is bracket order: section 1 holds draw positions
    1-16, section 2 positions 17-32, and so on.
    """
    starts = [(m.start(), int(m[1])) for m in BRACKET.finditer(wikitext)]
    if not starts:
        raise PageFormatError("no brackets found on the page")
    draw: list[str] = []
    matches: list[BracketMatch] = []
    for index, (start, size) in enumerate(starts):
        end = starts[index + 1][0] if index + 1 < len(starts) else len(wikitext)
        if size == 16:
            rounds = SECTION_ROUNDS
        elif size == 8:
            rounds = FINALS_ROUNDS
        else:
            raise PageFormatError(f"unexpected bracket of {size} players")
        cells: dict[tuple[int, int], dict[str, str]] = {}
        for rd, kind, slot, value in FIELD.findall(wikitext[start:end]):
            cells.setdefault((int(rd), int(slot)), {})[kind] = value
        for (rd, slot), cell in sorted(cells.items()):
            if rd not in rounds or slot % 2 == 0:
                continue
            other = cells.get((rd, slot + 1), {})
            names = player_name(cell.get("team", "")), player_name(other.get("team", ""))
            if size == 16 and rd == 1:
                draw.extend(names)
            if all(names):
                scores = cell.get("score", ""), other.get("score", "")
                walkover = next((i for i, text in enumerate(scores, 1) if "w/o" in text), None)
                matches.append(
                    BracketMatch(
                        rounds[rd],
                        names[0],
                        names[1],
                        sets_won(scores[0]),
                        sets_won(scores[1]),
                        walkover,
                    )
                )
    return draw, matches
