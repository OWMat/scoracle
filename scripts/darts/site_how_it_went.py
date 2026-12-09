"""The "How it went" page: my Scorito team against what the forecast expected.

`fragments(data, before, predictions, standings, team_log)` returns the page's generated parts, one
per section, as Markdown fragments (see site_pages.py for how pages include them):

- `data`: reports/wc-bracket.json, the tournament as it stands (results, captains, team);
- `before`: reports/wc-bracket-before.json, the forecast before the first match, with the
  simulated distribution of the team total (`team_forecast`, written by darts_forecast.py);
- `predictions`: the match probabilities stored before each match (wc-prediction-log.csv);
- `standings`: Scorito's own numbers after each round, typed into tournament/state.yaml
  under `scorito` (total points, place, number of teams);
- `team_log`: the forecast of my final total from every run after the team was locked
  (reports/wc-team-forecast-log.csv, written by darts_forecast.py).

Every part has a state for "nothing played yet", so the page reads as intended from the
first publication and fills in round by round.
"""

import math
from dataclasses import dataclass, field
from html import escape

from site_figures import Axis, figure, line, svg, text, y_ticks
from site_forecast import expected_points, points_note
from site_html import ROUND_LABELS, fragment, preview_note, raw, tile_row

SHORT_ROUNDS = {"QF": "Quarter-final", "SF": "Semi-final"}


@dataclass
class Cell:
    """One pick in one round."""

    state: str = ""  # "won", "lost" or "" (not played, or already out)
    base: float = 0.0  # points for the win, before the captain's multiplier
    bonus: float = 0.0  # extra points because the pick was captain
    captain: bool = False


@dataclass
class Pick:
    player: dict
    expected: float  # expected points before the first match, without captain
    cells: dict[str, Cell] = field(default_factory=dict)

    @property
    def base(self) -> float:
        return sum(cell.base for cell in self.cells.values())

    @property
    def total(self) -> float:
        return sum(cell.base + cell.bonus for cell in self.cells.values())


def round_names(data: dict) -> list[str]:
    return [r["name"] for r in data["rounds"]]


def picks(data: dict, before: dict) -> list[Pick]:
    """My team, by category and expected points, with what each pick did in every round."""
    earlier = {p["name"]: p for p in before["players"]}
    won = {(r["round"], r["winner"]) for r in data["results"]}
    lost = {(r["round"], r["loser"]) for r in data["results"]}
    team = []
    for p in (p for p in data["players"] if p["in_team"]):
        pick = Pick(p, expected_points(earlier.get(p["name"], p), before))
        for rnd in round_names(data):
            captain = data["captains"].get(rnd) == p["name"]
            cell = Cell(captain=captain)
            if (rnd, p["name"]) in won:
                cell.state = "won"
                cell.base = data["points"][rnd][p["category"]]
                if captain:
                    cell.bonus = cell.base * (data["captain_multiplier"][rnd] - 1)
            elif (rnd, p["name"]) in lost:
                cell.state = "lost"
            pick.cells[rnd] = cell
        team.append(pick)
    return sorted(team, key=lambda pick: (pick.player["category"], -pick.expected))


def played_rounds(data: dict) -> list[str]:
    seen = {r["round"] for r in data["results"]}
    return [rnd for rnd in round_names(data) if rnd in seen]


def expected_before(data: dict, before: dict) -> dict[str, tuple[float, float | None]]:
    """Per round, as forecast before the first match: (points from wins, captain's extra).
    The captain's part comes from the team simulation and is None in an older report."""
    earlier = {p["name"]: p for p in before["players"]}
    bonus = before.get("team_forecast", {}).get("captain_bonus", {})
    expected = {}
    for rnd in round_names(data):
        wins = sum(
            earlier[p["name"]]["chances"][rnd] * before["points"][rnd][p["category"]]
            for p in data["players"]
            if p["in_team"] and p["name"] in earlier
        )
        expected[rnd] = (wins, bonus.get(rnd))
    return expected


def expected_at_round(data: dict, predictions: dict) -> dict[str, float]:
    """Per round, from the match probabilities stored just before it: the expected points
    of the picks still in, with the multiplier for the captain I chose."""
    team = {p["name"]: p for p in data["players"] if p["in_team"]}
    expected: dict[str, float] = {}
    for (rnd, _), chances in predictions.items():
        for name, chance in chances.items():
            if name not in team or rnd not in data["points"]:
                continue
            factor = data["captain_multiplier"][rnd] if data["captains"].get(rnd) == name else 1
            points = data["points"][rnd][team[name]["category"]]
            expected[rnd] = expected.get(rnd, 0.0) + chance * points * factor
    return expected


def round_points(team: list[Pick], rnd: str) -> tuple[float, float]:
    """(points from wins, captain's extra) my team scored in a round."""
    return (
        sum(pick.cells[rnd].base for pick in team),
        sum(pick.cells[rnd].bonus for pick in team),
    )


def top_share(standing: dict) -> float | None:
    """The share of teams at or above my place, e.g. 0.04 for the top 4%."""
    if not standing.get("place") or not standing.get("teams"):
        return None
    return standing["place"] / standing["teams"]


def share_text(share: float) -> str:
    return f"top {share:.0%}" if share >= 0.095 else f"top {share:.1%}"


# --- summary ----------------------------------------------------------------------------------


def render_summary(data: dict, before: dict, standings: dict) -> str:
    team = picks(data, before)
    played = played_rounds(data)
    forecast = before.get("team_forecast")
    if not played:
        wins = sum(pick.expected for pick in team)
        numbers = []
        if forecast:
            numbers += [
                (
                    f"{forecast['mean_total']:,.0f}",
                    f"expected points: {forecast['mean_base']:,.0f} from wins and "
                    f"{forecast['mean_total'] - forecast['mean_base']:,.0f} from the captain",
                ),
                (
                    f"{forecast['percentiles'][9]:,.0f} to {forecast['percentiles'][89]:,.0f}",
                    "the range of 80% of the simulated tournaments",
                ),
            ]
        else:
            numbers.append((f"{wins:,.0f}", "expected points from wins, before the captain"))
        numbers.append((str(len(team)), "players in the team"))
        return fragment(preview_note(data), tile_row(numbers))
    computed = sum(pick.total for pick in team)
    last = standings.get(played[-1], {})
    total = last.get("points_total") or computed
    finished = len(data["results"]) == len(data["players"]) - 1
    numbers = [(f"{total:,.0f}", f"Scorito points{'' if finished else ' so far'}")]
    share = top_share(last)
    if share is not None:
        numbers.append(
            (
                share_text(share),
                f"place {last['place']:,} of {last['teams']:,} teams in Scorito's ranking",
            )
        )
    winners = sum(any(c.state == "won" for c in pick.cells.values()) for pick in team)
    numbers.append((f"{winners} of {len(team)}", "picks that won at least one match"))
    captain_rounds = [rnd for rnd in played if data["captains"].get(rnd)]
    captain_wins = sum(any(pick.cells[rnd].bonus for pick in team) for rnd in captain_rounds)
    if captain_rounds:
        numbers.append(
            (f"{captain_wins} of {len(captain_rounds)}", "rounds in which my captain won")
        )
    blocks = [preview_note(data), tile_row(numbers)]
    if last.get("points_total") and abs(last["points_total"] - computed) > 0.5:
        blocks.append(
            raw(
                '<p class="sc-note">Scorito\'s total differs from the total computed from the '
                f"results and the points table ({computed:,.0f}): the tables below use the "
                "computed points per round.</p>"
            )
        )
    return fragment(*blocks)


# --- points per round -------------------------------------------------------------------------


def nice_ceiling(value: float) -> float:
    """A round number at or above a value, for the top of an axis with ticks at quarters."""
    magnitude = 10 ** math.floor(math.log10(max(value, 1.0)))
    return next(magnitude * m for m in (1, 2, 4, 6, 8, 10) if value <= magnitude * m)


def points_figure(data: dict, before: dict, predictions: dict) -> str:
    """Per round: the points scored (wins, and the captain's extra on top), next to what
    was expected before the tournament and just before the round."""
    team = picks(data, before)
    rounds = round_names(data)
    played = set(played_rounds(data))
    early = expected_before(data, before)
    late = expected_at_round(data, predictions)
    scored = {rnd: round_points(team, rnd) for rnd in rounds}
    highest = max(
        [sum(scored[rnd]) for rnd in rounds]
        + [wins + (bonus or 0) for wins, bonus in early.values()]
        + list(late.values())
    )
    left, right, top, bottom, height = 48, 632, 40, 250, 290
    y = Axis(0, nice_ceiling(highest), bottom, top)
    step = (right - left) / len(rounds)
    ticks = [y.high * i / 4 for i in range(5)]
    body = [*y_ticks(y, ticks, left, right, ",.0f")]
    for index, rnd in enumerate(rounds):
        x0 = left + step * index
        centre = x0 + step / 2
        wins, bonus = scored[rnd]
        label = SHORT_ROUNDS.get(rnd, ROUND_LABELS[rnd])
        body.append(text(centre, bottom + 18, label, "middle", "tick"))
        if rnd in played:
            tip = f"{ROUND_LABELS[rnd]}: {wins:g} from wins, {bonus:g} extra from the captain"
            body.append(f"<g><title>{escape(tip)}</title>")
            if wins:
                body.append(
                    f'<rect x="{centre - 20:.1f}" y="{y(wins):.1f}" width="40" '
                    f'height="{bottom - y(wins):.1f}" rx="3" class="bar"/>'
                )
            if bonus:
                body.append(
                    f'<rect x="{centre - 20:.1f}" y="{y(wins + bonus):.1f}" width="40" '
                    f'height="{max(y(wins) - y(wins + bonus) - 2, 1):.1f}" rx="3" '
                    'class="bar light"/>'
                )
            body.append("</g>")
            body.append(
                text(centre, y(wins + bonus) - 6, f"{wins + bonus:g}", "middle", "label strong")
            )
        early_wins, early_bonus = early[rnd]
        early_total = early_wins + (early_bonus or 0)
        body.append(
            f'<line x1="{centre - 30:.1f}" x2="{centre + 30:.1f}" y1="{y(early_total):.1f}" '
            f'y2="{y(early_total):.1f}" class="expected early"><title>{ROUND_LABELS[rnd]}: '
            f"{early_total:.0f} expected before the tournament</title></line>"
        )
        if rnd in late:
            body.append(
                f'<line x1="{centre - 30:.1f}" x2="{centre + 30:.1f}" y1="{y(late[rnd]):.1f}" '
                f'y2="{y(late[rnd]):.1f}" class="expected"><title>{ROUND_LABELS[rnd]}: '
                f"{late[rnd]:.0f} expected just before the round</title></line>"
            )
    legend = [
        ('<rect x="0" y="-9" width="16" height="10" rx="2" class="bar"/>', "points from wins"),
        (
            '<rect x="0" y="-9" width="16" height="10" rx="2" class="bar light"/>',
            "extra from the captain",
        ),
        ('<line x1="0" x2="16" y1="-4" y2="-4" class="expected"/>', "expected before the round"),
        (
            '<line x1="0" x2="16" y1="-4" y2="-4" class="expected early"/>',
            "expected before the tournament",
        ),
    ]
    x_pos = left
    for mark, label in legend:
        body.append(f'<g transform="translate({x_pos} 16)">{mark}</g>')
        body.append(text(x_pos + 22, 16, label, cls="tick"))
        x_pos += 34 + 6.2 * len(label)
    with_captain = any(bonus is not None for _, bonus in early.values())
    caption = (
        "Points of my team per round. The dashed line is the expectation before the first "
        "match"
        + (", the captain's extra included" if with_captain else ", without the captain")
        + "; the solid line is the expectation from the match probabilities stored just "
        "before that round, for the picks still in and the captain I chose."
    )
    return figure(svg(height, body, "Points per round against the expectation"), caption)


def rounds_table(data: dict, before: dict, predictions: dict, standings: dict) -> str:
    team = picks(data, before)
    played = set(played_rounds(data))
    early = expected_before(data, before)
    late = expected_at_round(data, predictions)
    rows, total = [], 0.0
    for rnd in round_names(data):
        early_wins, early_bonus = early[rnd]
        expected = late.get(rnd, early_wins + (early_bonus or 0))
        if rnd not in played:
            rows.append(
                f'<tr><td class="name">{ROUND_LABELS[rnd]}</td><td class="name">–</td>'
                f"<td>–</td><td>–</td><td>{expected:,.0f}</td><td>–</td><td>–</td><td>–</td></tr>"
            )
            continue
        wins, bonus = round_points(team, rnd)
        total += wins + bonus
        captain = data["captains"].get(rnd)
        captain_text = "–"
        if captain:
            cell = next((p.cells[rnd] for p in team if p.player["name"] == captain), None)
            outcome = cell.state if cell and cell.state else "did not play"
            captain_text = f"{escape(captain)} ({outcome})"
        in_round = [p for p in team if p.cells[rnd].state]
        winners = sum(p.cells[rnd].state == "won" for p in in_round)
        standing = standings.get(rnd, {})
        share = top_share(standing)
        place = f"{standing['place']:,}" if standing.get("place") else "–"
        top = share_text(share).removeprefix("top ") if share is not None else "–"
        rows.append(
            f'<tr><td class="name">{ROUND_LABELS[rnd]}</td><td class="name">{captain_text}</td>'
            f'<td>{winners} of {len(in_round)}</td><td class="strong">{wins + bonus:g}</td>'
            f"<td>{expected:,.0f}</td><td>{total:,.0f}</td><td>{place}</td><td>{top}</td></tr>"
        )
    return raw(
        '<div class="sc-scroll"><table class="sc-table"><thead><tr><th class="name">Round</th>'
        '<th class="name">Captain</th><th>Picks that won</th><th>Points</th><th>Expected</th>'
        '<th>Total</th><th title="My place in Scorito\'s ranking after the round">Place</th>'
        '<th title="The share of teams at or above my place">Top</th></tr></thead><tbody>'
        + "".join(rows)
        + "</tbody></table></div>"
        '<p class="sc-note">Expected: from the match probabilities stored just before the '
        "round; for a round whose matches are not known yet, the expectation before the "
        f"tournament. Points are computed from the results; {points_note(data)}. Place and "
        "number of teams are read from Scorito after each round.</p>"
    )


# --- place in Scorito's ranking ---------------------------------------------------------------


def standing_figure(data: dict, standings: dict) -> str:
    """My place after each round, as the share of teams at or above it."""
    points = [
        (rnd, top_share(standings[rnd]), standings[rnd])
        for rnd in round_names(data)
        if rnd in standings and top_share(standings[rnd]) is not None
    ]
    if not points:
        return raw(
            '<p class="sc-note sc-status"><span class="sc-badge">Not yet</span> My place in '
            "Scorito's ranking is added here after each round, as the share of all teams at "
            "or above it.</p>"
        )
    rounds = round_names(data)
    left, right, top, bottom, height = 48, 632, 22, 170, 206
    worst = max(share for _, share, _ in points)
    y = Axis(0, max(0.05, min(1.0, worst * 1.25)), top, bottom)  # the top of the ranking is up
    step = (right - left) / len(rounds)
    x = {rnd: left + step * (i + 0.5) for i, rnd in enumerate(rounds)}
    body = [*y_ticks(y, [y.high * i / 4 for i in range(5)], left, right, ".0%")]
    body += [
        text(x[rnd], bottom + 18, SHORT_ROUNDS.get(rnd, ROUND_LABELS[rnd]), "middle", "tick")
        for rnd in rounds
    ]
    path = " ".join(f"{x[rnd]:.1f},{y(share):.1f}" for rnd, share, _ in points)
    body.append(f'<polyline points="{path}" fill="none" class="whisker"/>')
    for rnd, share, standing in points:
        tip = f"After {ROUND_LABELS[rnd].lower()}: place {standing['place']:,} of "
        tip += f"{standing['teams']:,} teams"
        body += [
            f'<circle cx="{x[rnd]:.1f}" cy="{y(share):.1f}" r="5" class="dot ring">'
            f"<title>{escape(tip)}</title></circle>",
            text(x[rnd], y(share) - 10, share_text(share), "middle", "label strong"),
        ]
    return raw(
        figure(
            svg(height, body, "My place in Scorito's ranking after each round"),
            "My place in Scorito's ranking after each round, as the share of all teams at or "
            "above it: the higher the point, the better.",
        )
    )


# --- the team, match by match -----------------------------------------------------------------


def team_grid(data: dict, before: dict) -> str:
    team = picks(data, before)
    rounds = round_names(data)
    head = '<div class="h"></div><div class="h name">Player</div>'
    head += "".join(f'<div class="h">{rnd}</div>' for rnd in rounds)
    head += '<div class="h">Points</div>'
    rows = []
    for pick in team:
        cells = []
        for rnd in rounds:
            cell = pick.cells[rnd]
            label = ROUND_LABELS[rnd]
            captain = " cap" if cell.captain else ""
            note = ", as captain" if cell.captain else ""
            if cell.state == "won":
                cells.append(
                    f'<div class="c won{captain}" title="{label}: won{note}, '
                    f'{cell.base + cell.bonus:g} points">{cell.base + cell.bonus:g}</div>'
                )
            elif cell.state == "lost":
                cells.append(f'<div class="c lost{captain}" title="{label}: lost{note}">lost</div>')
            else:
                cells.append(f'<div class="c{captain}"></div>')
        rows.append(
            f'<div class="cat">{escape(pick.player["category"])}</div>'
            f'<div class="who">{escape(pick.player["name"])}</div>{"".join(cells)}'
            f'<div class="sum">{f"{pick.total:g}" if data["results"] else "–"}</div>'
        )
    columns = f"grid-template-columns: 1.4rem minmax(9rem, 1.6fr) repeat({len(rounds)}, 1fr) 3.4rem"
    return raw(
        f'<div class="sc-scroll"><div class="sc-grid" style="{columns}">{head}{"".join(rows)}'
        "</div></div>"
        '<div class="sc-key"><span><i class="won"></i>won, with the points earned</span>'
        '<span><i class="cap"></i>captain in that round</span>'
        '<span><i class="lost"></i>lost</span></div>'
    )


# --- picks against the expectation ------------------------------------------------------------


def picks_figure(data: dict, before: dict) -> str:
    """Per pick: the points from wins against the expectation before the first match.
    Both without the captain's multiplier, so they compare like with like."""
    team = picks(data, before)
    started = bool(data["results"])
    left, right, top, row = 150, 600, 26, 19
    bottom = top + row * len(team)
    height = bottom + 34
    highest = max([pick.expected for pick in team] + [pick.base for pick in team])
    x = Axis(0, nice_ceiling(highest), left, right)
    body = []
    for value in [x.high * i / 4 for i in range(5)]:
        body += [
            line(x(value), top - 4, x(value), bottom, "grid"),
            text(x(value), bottom + 16, f"{value:,.0f}", "middle", "tick"),
        ]
    for index, pick in enumerate(team):
        cy = top + row * index + row / 2
        name = pick.player["name"]
        tip = f"{name} ({pick.player['category']}): {pick.expected:.0f} expected"
        tip += f", {pick.base:g} scored" if started else ""
        body.append(text(left - 8, cy + 4, name, "end", "label"))
        body.append(f"<g><title>{escape(tip)}</title>")
        if pick.base:
            body.append(
                f'<rect x="{left}" y="{cy - 5:.1f}" width="{x(pick.base) - left:.1f}" '
                'height="10" rx="3" class="bar"/>'
            )
        body.append(
            f'<circle cx="{x(pick.expected):.1f}" cy="{cy:.1f}" r="4.5" class="dot-hollow"/></g>'
        )
    body += [
        f'<circle cx="{left + 5}" cy="10" r="4.5" class="dot-hollow"/>',
        text(left + 16, 14, "expected before the first match", cls="tick"),
        f'<rect x="{left + 220}" y="5" width="16" height="10" rx="2" class="bar"/>',
        text(left + 242, 14, "scored", cls="tick"),
        text((left + right) / 2, height - 4, "points from wins", "middle", "axis"),
    ]
    caption = (
        "Points from wins per pick, without the captain's multiplier, against the expected "
        "points before the first match. A pick far to the right of its circle did better "
        "than forecast; a circle without a bar is a pick that did not win a match."
        if started
        else "Expected points per pick before the first match, without the captain's "
        "multiplier. The bars with the points scored are added as the rounds are played."
    )
    return figure(svg(height, body, "Points per pick against the expectation"), caption)


# --- the total against the simulated tournaments ----------------------------------------------


def histogram_figure(data: dict, before: dict, standings: dict) -> str:
    """The forecast before the first match: how often each team total came up in the
    simulated tournaments. My own total is marked once the tournament is over; a total so
    far is shown in the round-by-round figure instead, as it is not comparable to these."""
    forecast = before.get("team_forecast", {})
    histogram = forecast.get("histogram")
    if not histogram:
        return raw(
            '<p class="sc-note sc-status"><span class="sc-badge">Not yet</span> The '
            "distribution of the team total over the simulated tournaments is drawn here "
            "from the next forecast run on.</p>"
        )
    width, counts, n = histogram["width"], histogram["counts"], forecast["simulations"]
    low, high = histogram["start"], histogram["start"] + width * len(counts)
    pct = forecast["percentiles"]
    finished = len(data["results"]) == len(data["players"]) - 1
    actual = None
    if finished:
        team = picks(data, before)
        last = played_rounds(data)[-1]
        actual = standings.get(last, {}).get("points_total") or sum(p.total for p in team)
        low, high = min(low, actual - width), max(high, actual + width)
    left, right, top, bottom, height = 56, 616, 34, 196, 238
    x = Axis(low, high, left, right)
    tallest = nice_ceiling(100 * max(counts) / n)
    y = Axis(0, tallest, bottom, top)
    body = y_ticks(y, [tallest * q / 4 for q in range(5)], left, right, ".1f")
    for i, count in enumerate(counts):
        if not count:
            continue
        edge = histogram["start"] + i * width
        share = 100 * count / n
        bar_width = x(edge + width) - x(edge) - 2  # a 2 px gap between bars
        body.append(
            f'<rect x="{x(edge) + 1:.1f}" y="{y(share):.1f}" width="{bar_width:.1f}" '
            f'height="{bottom - y(share):.1f}" rx="2" class="bar"><title>{edge:,.0f}–'
            f"{edge + width:,.0f} points: {share:.1f}% of the simulated tournaments</title></rect>"
        )
    step = 1000 if high - low > 3000 else 500
    for value in range(math.ceil(low / step) * step, int(high) + 1, step):
        body.append(text(x(value), bottom + 18, f"{value:,}", "middle", "tick"))
    median = pct[49]
    # The median's label goes on the side away from my total, so the two never overlap.
    left_of_line = actual is not None and actual >= median
    body += [
        line(x(median), top - 6, x(median), bottom, "expected"),
        text(
            x(median) + (-6 if left_of_line else 6),
            top + 4,
            f"median {median:,.0f}",
            "end" if left_of_line else "start",
            "label",
        ),
        text(left - 8, top - 16, "% of tournaments", "start", "tick"),
    ]
    caption = (
        f"The total of my team in {n:,} simulated tournaments, as forecast before the first "
        f"match, in bins of {width} points. Half of the tournaments end between "
        f"{pct[24]:,.0f} and {pct[74]:,.0f}, nine in ten between {pct[4]:,.0f} and "
        f"{pct[94]:,.0f}."
    )
    if actual is not None:
        below = sum(value < actual for value in pct)
        body += [
            line(x(actual), top - 6, x(actual), bottom, "whisker"),
            f'<circle cx="{x(actual):.1f}" cy="{top - 6}" r="5" class="dot ring"/>',
            text(x(actual) + 8, top - 2, f"my total {actual:,.0f}", "start", "label strong"),
        ]
        caption += (
            f" The marked line is the total I scored: higher than in about {below}% of the "
            "simulated tournaments."
        )
    return raw(figure(svg(height, body, "My team total in the simulated tournaments"), caption))


def forecast_by_round(team_log: list[dict]) -> dict[int, dict]:
    """Per stage (0 = before the first match, k = after round k is complete), the last
    forecast of the final total that was logged at that stage."""
    stages: dict[int, dict] = {}
    for row in sorted(team_log, key=lambda row: row["logged_at"]):
        stage = int(row["completed_rounds"])
        if stage == 0 and int(row["results_entered"]):
            continue  # round 1 under way: neither "before" nor "after round 1"
        stages[stage] = row
    return stages


def progress_figure(data: dict, before: dict, team_log: list[dict]) -> str:
    """The forecast of my final total after each round, with the points scored so far."""
    stages = forecast_by_round(team_log)
    if not stages:
        return raw(
            '<p class="sc-note sc-status"><span class="sc-badge">Not yet</span> From the '
            "first forecast after the team is locked, this figure shows the forecast of the "
            "final total after every round, next to the points scored so far.</p>"
        )
    rounds = round_names(data)
    labels = ["Before", *(SHORT_ROUNDS.get(r, ROUND_LABELS[r]) for r in rounds)]
    team = picks(data, before)
    so_far, scored = [0.0], 0.0
    for rnd in rounds:
        wins, bonus = round_points(team, rnd)
        scored += wins + bonus
        so_far.append(scored)
    left, right, top, bottom, height = 56, 616, 16, 236, 272
    slot = (right - left) / len(labels)
    centre = [left + slot * (i + 0.5) for i in range(len(labels))]
    top_value = nice_ceiling(max(float(row["p95"]) for row in stages.values()))
    y = Axis(0, top_value, bottom, top)
    body = y_ticks(y, [top_value * q / 4 for q in range(5)], left, right, ",.0f")
    body += [
        text(c, bottom + 18, label, "middle", "tick")
        for c, label in zip(centre, labels, strict=True)
    ]
    half = min(14.0, slot / 4)
    for stage, row in stages.items():
        c = centre[stage]
        p5, p25, p50, p75, p95 = (float(row[k]) for k in ("p5", "p25", "p50", "p75", "p95"))
        tip = (
            f"{labels[stage]}: final total forecast {p50:,.0f} (median); half of the simulated "
            f"tournaments between {p25:,.0f} and {p75:,.0f}, nine in ten between {p5:,.0f} and "
            f"{p95:,.0f}"
        )
        body += [
            f'<rect x="{c - half:.1f}" y="{y(p95):.1f}" width="{2 * half:.1f}" '
            f'height="{y(p5) - y(p95):.1f}" rx="4" class="band"><title>{tip}</title></rect>',
            f'<rect x="{c - half:.1f}" y="{y(p75):.1f}" width="{2 * half:.1f}" '
            f'height="{y(p25) - y(p75):.1f}" rx="4" class="band mid"><title>{tip}</title></rect>',
            line(c - half - 4, y(p50), c + half + 4, y(p50), "expected"),
        ]
    last = max(stages)
    for i in range(1, last + 1):
        body.append(line(centre[i - 1], y(so_far[i - 1]), centre[i], y(so_far[i]), "whisker"))
    for i in range(last + 1):
        body.append(
            f'<circle cx="{centre[i]:.1f}" cy="{y(so_far[i]):.1f}" r="5" class="dot ring">'
            f"<title>{labels[i]}: {so_far[i]:,.0f} points scored</title></circle>"
        )
    label_x = centre[last] + half + 8
    y_scored, y_forecast = y(so_far[last]), y(float(stages[last]["p50"]))
    if abs(y_scored - y_forecast) < 14:  # after the final both are the final total
        body.append(text(label_x, y_scored + 4, "final total", "start", "label"))
    else:
        body.append(text(label_x, y_scored + 4, "scored", "start", "label"))
        body.append(text(label_x, y_forecast + 4, "forecast", "start", "label"))
    caption = (
        "Bands: the forecast of my final total at each stage, from the simulated tournaments "
        "(inner band half of them, outer band nine in ten, line the median); the points "
        "already scored are part of every simulated total. Points: what my team had scored "
        "by then, captain included. As rounds are played the forecast narrows towards the "
        "final total."
    )
    return raw(figure(svg(height, body, "The forecast of my final total, round by round"), caption))


# --- putting it together ----------------------------------------------------------------------


def fragments(
    data: dict, before: dict, predictions: dict, standings: dict, team_log: list[dict]
) -> dict[str, str]:
    return {
        "went-summary.md": render_summary(data, before, standings),
        "went-rounds.md": fragment(
            raw(points_figure(data, before, predictions)),
            rounds_table(data, before, predictions, standings),
        ),
        "went-standing.md": fragment(standing_figure(data, standings)),
        "went-team.md": fragment(team_grid(data, before)),
        "went-picks.md": fragment(raw(picks_figure(data, before))),
        "went-distribution.md": fragment(histogram_figure(data, before, standings)),
        "went-progress.md": fragment(progress_figure(data, before, team_log)),
    }
