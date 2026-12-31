"""The forecast pages: the Elo ranking, the heatmap of chances, the bracket, the team panel,
the key numbers at the top of the forecast page, and the event's card on the home page.

Each `render_*` function takes the contents of reports/wc-bracket.json (`data`) and returns
one Markdown fragment.
"""

import csv
from dataclasses import dataclass
from html import escape
from pathlib import Path

from site_html import (
    HEAT_EDGES,
    ROUND_LABELS,
    data_tag,
    filters,
    fragment,
    heat_level,
    pct,
    pick_dot,
    preview_note,
    raw,
    stage,
    tile_row,
)
from site_method import Experiment

# --- ranking ----------------------------------------------------------------------------------


def rank_difference(row: dict) -> str:
    """World ranking minus Elo rank: positive means the Elo rates the player higher."""
    if not row["world_rank"]:
        return "–"
    difference = int(row["world_rank"]) - int(row["rank"])
    return "0" if difference == 0 else f"{'+' if difference > 0 else '−'}{abs(difference)}"


def difference_cell(row: dict) -> str:
    """The difference with an arrow, so the direction reads without the sign."""
    text = rank_difference(row)
    if text in ("–", "0"):
        return f'<span class="move none">{text}</span>'
    up = text.startswith("+")
    arrow = f'<span class="{"up" if up else "down"}">{"▲" if up else "▼"}</span>'
    return f'<span class="move">{arrow} {text[1:]}</span>'


def render_ranking(reports: Path, data: dict) -> str:
    """The Elo ranking in two views: the top 100 overall, and everyone in the tournament."""
    with (reports / "darts-elo-ranking.csv").open(encoding="utf-8", newline="") as handle:
        ranked = {row["player"]: row for row in csv.DictReader(handle)}
    field = {p["name"]: p for p in data["players"]}
    top = set(list(ranked)[:100])
    rows = [ranked[name] for name in ranked if name in top or name in field]
    # Tournament players without 30 matches are not in the ranking file: add them with the
    # rating the forecast uses for them.
    rows += [
        {"rank": "", "player": name, "elo": str(p["elo"]), "world_rank": p["world_rank"] or ""}
        for name, p in field.items()
        if name not in ranked
    ]
    rows.sort(key=lambda r: -int(r["elo"]))
    low = min(int(r["elo"]) for r in rows) - 40
    high = max(int(r["elo"]) for r in rows)
    table = [
        '<div class="sc-scroll"><table class="sc-table sc-filterable"><thead><tr><th>#</th>'
        '<th class="name">Player</th><th>Cat.</th><th>Elo</th><th class="name"></th>'
        '<th>World ranking</th><th title="Places higher (▲) or lower (▼) in the Elo ranking '
        'than in the world ranking">Elo vs world</th><th>Won–lost</th><th>Last match</th>'
        "</tr></thead><tbody>"
    ]
    for r in rows:
        player = field.get(r["player"])
        classes = " ".join(
            name for name, on in (("top", r["player"] in top), ("field", player)) if on
        )
        hidden = "" if r["player"] in top else " hidden"
        width = 100 * (int(r["elo"]) - low) / (high - low)
        record = f"{r['wins']}–{r['losses']}" if r.get("wins") else "–"
        table.append(
            f'<tr class="{classes}" data-name="{escape(r["player"].lower())}"{hidden}>'
            f'<td class="rank">{r["rank"] or "–"}</td>'
            f'<td class="name">{pick_dot(player) if player else ""}{escape(r["player"])}'
            f"{data_tag(player) if player else ''}</td>"
            f'<td class="sc-cat">{escape(player["category"]) if player else ""}</td>'
            f'<td class="strong">{r["elo"]}</td><td class="name sc-barcell">'
            f'<span class="sc-bar" style="width:{width:.0f}%"></span></td>'
            f"<td>{r['world_rank'] or '–'}</td>"
            f"<td>{difference_cell(r) if r['rank'] else '–'}</td>"
            f"<td>{record}</td><td>{r.get('last_match') or '–'}</td></tr>"
        )
    table.append("</tbody></table></div>")
    return fragment(
        raw(filters([("top", "Top 100"), ("field", f"In the tournament ({len(field)})")])),
        raw("".join(table)),
    )


# --- chances heatmap --------------------------------------------------------------------------


def render_chances(data: dict) -> str:
    rounds = [r["name"] for r in data["rounds"]]
    final = rounds[-1]
    players = sorted(data["players"], key=lambda p: -p["chances"][final])
    top = {p["name"] for p in players[:32]}
    edges = ["under 1%"] + [f"{edge:.0%}+" for edge in HEAT_EDGES]
    legend = "".join(
        f'<span><i style="background:var(--sc-h{level})"></i>{label}</span>'
        for level, label in list(enumerate(edges))[1:]
    )
    table = [
        '<div class="sc-scroll"><table class="sc-table sc-heat sc-filterable sc-comparable">'
        '<thead><tr><th class="name">Player</th><th>Cat.</th>'
        + "".join(f"<th>{escape(ROUND_LABELS[r])}</th>" for r in rounds)
        + "</tr></thead><tbody>"
    ]
    for p in players:
        classes = " ".join(
            name for name, on in (("top", p["name"] in top), ("team", p["in_team"])) if on
        )
        hidden = "" if p["name"] in top else " hidden"
        cells = "".join(
            f'<td class="cell heat{heat_level(p["chances"][r])}" title="{escape(p["name"])} wins '
            f'{ROUND_LABELS[r].lower()} in {p["chances"][r]:.1%} of simulated tournaments">'
            f"{pct(p['chances'][r])}</td>"
            for r in rounds
        )
        # The row carries its own numbers, so the comparison chart (assets/scoracle-js.html)
        # needs no second copy of the data.
        values = ",".join(f"{100 * p['chances'][r]:.1f}" for r in rounds)
        table.append(
            f'<tr class="{classes}" data-name="{escape(p["name"].lower())}" '
            f'data-label="{escape(p["name"])}" data-chances="{values}"{hidden}>'
            f'<td class="name">{pick_dot(p)}{escape(p["name"])}{data_tag(p)}</td>'
            f'<td class="sc-cat">{escape(p["category"])}</td>{cells}</tr>'
        )
    table.append("</tbody></table></div>")
    preselected = "|".join(p["name"] for p in players[:2])
    compare = (
        f'<div class="sc-compare" data-rounds="{escape("|".join(ROUND_LABELS[r] for r in rounds))}"'
        f' data-selected="{escape(preselected)}"><p class="sc-note">Click a row in the table to '
        "add or remove a player (four at most).</p></div>"
    )
    return fragment(
        raw(compare),
        raw(filters([("top", "Top 32"), ("team", "My team"), ("all", f"All {len(players)}")])),
        raw(
            f'<div class="sc-legend"><span>P(wins the round):</span>{legend}'
            '<span><span class="sc-dot"></span>my pick</span></div>'
        ),
        raw("".join(table)),
    )


# --- bracket ----------------------------------------------------------------------------------


@dataclass
class Slot:
    name: str | None  # the player, if known
    likely: tuple[str, float] | None = None  # otherwise: most likely player and their chance


@dataclass
class Match:
    round: str
    slots: tuple[Slot, Slot]
    winner: str | None = None
    score: str | None = None
    walkover: bool = False
    # For a played match: each player's chance in the last forecast logged before it.
    forecast: dict[str, float] | None = None


def build_rounds(data: dict) -> list[list[Match]]:
    """Every match of every round, in bracket order, with unknown slots filled by the most
    likely player to get there."""
    rounds = [r["name"] for r in data["rounds"]]
    chances = {p["name"]: p["chances"] for p in data["players"]}
    results = {(r["round"], frozenset((r["winner"], r["loser"]))): r for r in data["results"]}
    out = {r["loser"] for r in data["results"]}
    known: list[str | None] = [p["name"] for p in data["players"]]
    candidates: list[list[str]] = [[name] for name in known]
    all_rounds = []
    for index, rnd in enumerate(rounds):
        matches, next_known, next_candidates = [], [], []
        for i in range(0, len(known), 2):
            slots = []
            for name, pool in ((known[i], candidates[i]), (known[i + 1], candidates[i + 1])):
                alive = [c for c in pool if c not in out]
                likely = None
                if name is None and alive and index > 0:
                    best = max(alive, key=lambda c: chances[c][rounds[index - 1]])
                    likely = (best, chances[best][rounds[index - 1]])
                slots.append(Slot(name, likely))
            pair = (known[i], known[i + 1])
            result = results.get((rnd, frozenset(pair))) if all(pair) else None
            match = Match(rnd, (slots[0], slots[1]))
            if result:
                match.winner, match.score = result["winner"], result["score"]
                match.walkover = result["walkover"]
            matches.append(match)
            next_known.append(match.winner)
            next_candidates.append(
                [match.winner] if match.winner else candidates[i] + candidates[i + 1]
            )
        all_rounds.append(matches)
        known, candidates = next_known, next_candidates
    return all_rounds


def match_rows(match: Match, data: dict, players: dict[str, dict]) -> str:
    """The two players of a match: with the forecast before it and the sets once played, or
    with each player's chance of winning it."""
    rows = []
    # Sets for the winner and the loser; a walkover has no score.
    scores = match.score.split("-") if match.score else ["w/o", ""]
    for slot in match.slots:
        if slot.name is None:
            who = f"{escape(slot.likely[0])}?" if slot.likely else ""
            num = pct(slot.likely[1]) if slot.likely else ""
            title = "Most likely player to reach this match, and how likely" if slot.likely else ""
            player_attr = f' data-player="{escape(slot.likely[0])}"' if slot.likely else ""
            rows.append(
                f'<div class="sc-slot likely"{player_attr} title="{title}">'
                f'<span class="who">{who}</span><span class="num">{num}</span></div>'
            )
            continue
        player = players[slot.name]
        classes = ["sc-slot"]
        if player["in_team"]:
            classes.append("pick")
        if match.winner:
            won = match.winner == slot.name
            classes.append("won" if won else "lost")
            num = scores[0 if won else 1]
            if match.forecast and slot.name in match.forecast:
                before = pct(match.forecast[slot.name])
                num = (
                    f'<span class="pre" title="Forecast before the match">{before}</span>'
                    f"<span>{num}</span>"
                )
        else:
            num = pct(player["chances"][match.round])
        captain = data["captains"].get(match.round) == slot.name
        mark = "★ " if captain else ""
        note = "my pick, captain this round" if captain else "my pick" if player["in_team"] else ""
        title = f"{slot.name}, category {player['category']}, Elo {player['elo']}"
        title += f" ({note})" if note else ""
        rows.append(
            f'<div class="{" ".join(classes)}" data-player="{escape(slot.name)}" '
            f'title="{escape(title)}"><span class="who">{mark}{escape(slot.name)} '
            f'<span class="sc-cat">{escape(player["category"])}</span></span>'
            f'<span class="num">{num}</span></div>'
        )
    return "".join(rows)


def render_match(match: Match, data: dict, players: dict[str, dict]) -> str:
    return f'<div class="sc-match">{match_rows(match, data, players)}</div>'


def favourite_rows(section_players: list[dict], round_name: str) -> str:
    """The most likely last match of a section: the favourite of each half (players in draw
    order), each with the chance of coming out of the section. Two favourites from the same
    half can never meet in that match, so the section's second favourite overall is not shown
    when he shares a half with the first."""
    half = len(section_players) // 2
    rows = []
    for side in (section_players[:half], section_players[half:]):
        player = max(side, key=lambda p: p["chances"][round_name])
        rows.append(
            f'<div class="sc-slot{" pick" if player["in_team"] else ""}" '
            f'data-player="{escape(player["name"])}">'
            f'<span class="who">{escape(player["name"])}</span>'
            f'<span class="num">{pct(player["chances"][round_name])}</span></div>'
        )
    return "".join(rows)


def section_card(
    number: int, section_players: list[dict], last_match: Match, data: dict, players: dict
) -> str:
    """One section of the draw in short: its last match, drawn like every other match once
    both players are known, and as the favourite of each half until then. Links to the
    section's own bracket further down the page."""
    if all(slot.name for slot in last_match.slots):
        rows = match_rows(last_match, data, players)
    else:
        rows = favourite_rows(section_players, last_match.round)
    picks = sum(p["in_team"] for p in section_players)
    note = f" · {picks} of my picks" if picks else ""
    return (
        f'<a class="sc-match sc-section" href="#section-{number}" '
        f'title="Open section {number}"><div class="sc-section-title">Section {number}{note}'
        f"</div>{rows}</a>"
    )


def render_columns(
    columns: list[tuple[str, list[Match]]],
    data: dict,
    players: dict,
    lead: tuple[str, list[str]] | None = None,
) -> str:
    """Rounds side by side as a bracket. `lead` is an optional first column of ready-made
    cards (the sections), with its heading."""
    labels = ([lead[0]] if lead else []) + [ROUND_LABELS[rnd] for rnd, _ in columns]
    names = "".join(f"<span>{escape(label)}</span>" for label in labels)
    html = [
        f'<div class="sc-scroll"><div class="sc-round-names">{names}</div><div class="sc-bracket">'
    ]
    if lead:
        cards = "".join(f'<div class="sc-cell">{card}</div>' for card in lead[1])
        html.append(f'<div class="sc-round">{cards}</div>')
    for _, matches in columns:
        cards = "".join(
            f'<div class="sc-cell">{render_match(m, data, players)}</div>' for m in matches
        )
        html.append(f'<div class="sc-round">{cards}</div>')
    html.append("</div></div>")
    return "".join(html)


@dataclass
class TeamRow:
    player: dict
    wins: int
    status: str
    captain_rounds: list[str]
    points: float


def team_rows(data: dict) -> list[TeamRow]:
    """Our picks: how far they got and what they earned (captain bonus included)."""
    rounds = [r["name"] for r in data["rounds"]]
    wins: dict[str, list[str]] = {}
    lost_in = {r["loser"]: r["round"] for r in data["results"]}
    for r in data["results"]:
        wins.setdefault(r["winner"], []).append(r["round"])
    rows = []
    team = [p for p in data["players"] if p["in_team"]]
    for p in sorted(team, key=lambda p: (p["category"], p["name"])):
        won = wins.get(p["name"], [])
        earned = 0.0
        for rnd in won:
            captain = data["captains"].get(rnd) == p["name"]
            factor = data["captain_multiplier"][rnd] if captain else 1
            earned += data["points"][rnd][p["category"]] * factor
        if p["name"] in lost_in:
            status = f"out in {ROUND_LABELS[lost_in[p['name']]].lower()}"
        elif won and won[-1] == rounds[-1]:
            status = "champion"
        else:
            status = "still in" if data["results"] else "–"
        captain_rounds = [r for r in rounds if data["captains"].get(r) == p["name"]]
        rows.append(TeamRow(p, len(won), status, captain_rounds, earned))
    return rows


def team_heading(data: dict) -> str:
    return "My team" if data["team_locked"] else "The team the model would pick today"


def team_table(data: dict) -> str:
    rows = team_rows(data)
    body = "".join(
        f'<tr><td class="sc-cat">{escape(row.player["category"])}</td><td class="name">'
        f'<span class="sc-dot"></span>{escape(row.player["name"])}</td><td>{row.wins}</td>'
        f'<td class="name">{row.status}</td><td class="name">{", ".join(row.captain_rounds)}'
        f"</td><td>{row.points:g}</td></tr>"
        for row in rows
    )
    total = sum(row.points for row in rows)
    return (
        '<div class="sc-scroll"><table class="sc-table"><thead><tr><th>Cat.</th>'
        '<th class="name">Player</th><th>Wins</th><th class="name">Status</th>'
        '<th class="name">Captain in</th><th>Points</th></tr></thead><tbody>'
        + body
        + '<tr><td></td><td class="name"><b>Total</b></td><td></td><td></td><td></td>'
        f"<td><b>{total:g}</b></td></tr></tbody></table></div>"
        f'<p class="sc-note">Points earned so far, captain multiplier included; '
        f"{points_note(data)}.</p>"
    )


def expected_points(player: dict, data: dict) -> float:
    """Expected Scorito points of a player, before any captain multiplier: the sum over the
    rounds of P(wins the match in that round) times the points for that win."""
    return sum(
        chance * data["points"][rnd][player["category"]]
        for rnd, chance in player["chances"].items()
    )


def points_note(data: dict) -> str:
    placeholder = data["points_table"] != "scorito"
    return f"points table: {escape(data['points_table'])}" + (
        " (a placeholder until Scorito publishes the real one)" if placeholder else ""
    )


def team_panel(data: dict) -> str:
    """The picks by category: per player the chance of winning each round as a strip in the
    heatmap's colours, and the expected points."""
    rounds = [r["name"] for r in data["rounds"]]
    out = {r["loser"] for r in data["results"]}
    team = sorted(
        (p for p in data["players"] if p["in_team"]),
        key=lambda p: (p["category"], -expected_points(p, data)),
    )
    groups = []
    for category in sorted({p["category"] for p in team}):
        chips = []
        for p in (p for p in team if p["category"] == category):
            strip = "".join(
                f'<i class="heat{heat_level(p["chances"][r])}" '
                f'title="{ROUND_LABELS[r]}: {p["chances"][r]:.1%}"></i>'
                for r in rounds
            )
            gone = " out" if p["name"] in out else ""
            chips.append(
                f'<div class="sc-chip{gone}"><span class="who">{escape(p["name"])}'
                f"{data_tag(p)}</span>"
                f'<span class="num" title="Expected points">{expected_points(p, data):.0f}</span>'
                f'<span class="sc-strip">{strip}</span></div>'
            )
        groups.append(
            f'<div class="sc-team-cat">{escape(category)}</div>'
            f'<div class="sc-chips">{"".join(chips)}</div>'
        )
    total = sum(expected_points(p, data) for p in team)
    return (
        f'<div class="sc-team">{"".join(groups)}</div>'
        '<p class="sc-note">Per pick: the probability of winning the match in each of the '
        f"{len(rounds)} rounds (colours as in the heatmap) and the expected points, before the "
        f"captain's multiplier. Team total: {total:,.0f} expected points; {points_note(data)}.</p>"
    )


def render_team(data: dict) -> str:
    """Before the first result the panel only; from then on also the table of what the picks
    earned."""
    blocks = [f"## {team_heading(data)}", raw(team_panel(data))]
    if data["results"]:
        blocks.append(raw(team_table(data)))
    return fragment(*blocks)


# The legend under the bracket: each entry is a small sample drawn like the bracket itself.
BRACKET_KEY = raw(
    '<div class="sc-key sc-bracket-key">'
    '<span><span class="sc-sample pick">Name</span>my pick</span>'
    '<span><span class="sc-sample">★ Name</span>my captain</span>'
    '<span><span class="sc-sample"><b>Name</b><span class="pre">71%</span><b>3</b></span>'
    "played: forecast before it, sets won</span>"
    '<span><span class="sc-sample">Name<span class="num">58%</span></span>'
    "next match: chance of winning</span>"
    '<span><span class="sc-sample"><i>Name?</i><span class="num">40%</span></span>'
    "later: most likely to get there</span>"
    "</div>"
)


def render_bracket(
    data: dict, predictions: dict[tuple[str, frozenset[str]], dict[str, float]] | None = None
) -> str:
    """The whole tournament, then one bracket per section. `predictions` (from the
    prediction log) gives played matches the forecast that stood before them."""
    players = {p["name"]: p for p in data["players"]}
    all_rounds = build_rounds(data)
    for match in (m for rnd in all_rounds for m in rnd if m.winner):
        pair = frozenset(slot.name for slot in match.slots)
        match.forecast = (predictions or {}).get((match.round, pair))
    names = [r["name"] for r in data["rounds"]]
    section_rounds = 4 if len(names) == 7 else 0  # the 128 draw: sections of 16, then finals
    blocks = [preview_note(data)]
    n_sections = len(all_rounds[0]) // 8 if section_rounds else 0
    finals = [(names[i], all_rounds[i]) for i in range(section_rounds, len(names))]
    if n_sections:
        size = len(data["players"]) // n_sections
        cards = [
            section_card(n + 1, data["players"][n * size : (n + 1) * size], match, data, players)
            for n, match in enumerate(all_rounds[section_rounds - 1])
        ]
        tabs = "".join(
            f'<button data-section="{n}" aria-pressed="{str(n == 1).lower()}">'
            f"{'Section ' if n == 1 else ''}{n}</button>"
            for n in range(1, n_sections + 1)
        )
        blocks += [
            raw(render_columns(finals, data, players, lead=("Sections · rounds 1–4", cards))),
            BRACKET_KEY,
            # Without JavaScript the buttons do nothing and every section stays visible.
            raw(
                '<div class="sc-filters sc-tabs" role="group" aria-label="Which section to '
                f'show">{tabs}<button data-section="all" aria-pressed="false">All sections'
                "</button></div>"
            ),
        ]
    else:
        blocks += [raw(render_columns(finals, data, players)), BRACKET_KEY]
    for section in range(n_sections):
        columns = []
        for i in range(section_rounds):
            per_section = 8 >> i
            start = section * per_section
            columns.append((names[i], all_rounds[i][start : start + per_section]))
        blocks.append(f"## Section {section + 1} {{#section-{section + 1}}}")
        blocks.append(raw(render_columns(columns, data, players)))
    return fragment(*blocks)


# --- summaries --------------------------------------------------------------------------------


def tiles(data: dict, before: dict) -> str:
    """Key numbers: about the forecast before the tournament, about the team once it runs."""
    final = before["rounds"][-1]["name"]
    favourite = max(before["players"], key=lambda p: p["chances"][final])
    rows = team_rows(data)
    matches = len(data["players"]) - 1
    numbers = [(pct(favourite["chances"][final]), f"title probability of {favourite['name']}")]
    if not data["results"]:
        team_points = sum(expected_points(row.player, data) for row in rows)
        first_round = len(data["players"]) // 2
        numbers += [
            (f"{team_points:,.0f}", "expected points of the team, before the captain's multiplier"),
            (
                f"{data.get('priced_matches', 0)} of {first_round}",
                "round 1 matches with bookmaker odds",
            ),
        ]
    else:
        out = {r["loser"] for r in data["results"]}
        still_in = sum(row.player["name"] not in out for row in rows)
        finished = len(data["results"]) == matches
        if finished:
            champion = next(r["winner"] for r in data["results"] if r["round"] == final)
            numbers.append((champion, "won the title"))
        else:
            numbers += [
                (f"{len(data['results'])} of {matches}", "matches played"),
                (f"{still_in} of {len(rows)}", "of my picks still in"),
            ]
        numbers += [
            (
                f"{sum(row.points for row in rows):g}",
                f"Scorito points{'' if finished else ' so far'}",
            ),
        ]
    return tile_row(numbers)


def title_chances(data: dict, top: int) -> str:
    """The players most likely to win the title, as bars."""
    final = data["rounds"][-1]["name"]
    players = sorted(data["players"], key=lambda p: -p["chances"][final])[:top]
    widest = players[0]["chances"][final] or 1
    bars = "".join(
        f'<tr><td class="name">{pick_dot(p)}{escape(p["name"])}</td>'
        f'<td class="sc-cat">{escape(p["category"])}</td><td class="name sc-barcell wide">'
        f'<span class="sc-bar" style="width:{100 * p["chances"][final] / widest:.0f}%"></span>'
        f"</td><td>{pct(p['chances'][final])}</td></tr>"
        for p in players
    )
    return raw(
        '<div class="sc-scroll"><table class="sc-table sc-titles"><thead><tr>'
        '<th class="name">Player</th><th>Cat.</th><th class="name"></th><th>P(title)</th>'
        f"</tr></thead><tbody>{bars}</tbody></table></div>"
    )


def render_summary(data: dict, before: dict | None = None) -> str:
    """The status note and the key numbers, for the top of the event's forecast page.
    `before` is the forecast as it stood before the first match (default: the latest). The
    title probabilities are the last column of the heatmap below it."""
    before = before or data
    return fragment(preview_note(before), tiles(data, before))


def evidence_tiles(validation: dict, experiments: list["Experiment"]) -> str:
    """How the rating model did in the walk-forward test, and how many ideas were tried."""
    newest, baseline = list(validation["models"])[-1], list(validation["models"])[0]
    scores = validation["models"]
    gain = next(
        c
        for c in validation["bootstrap"]["comparisons"]
        if c["new"] == newest and c["old"] == baseline
    )
    n_main, n_all = validation["matches"]["main"], validation["matches"]["all"]
    promoted = sum(e.decision == "promoted" for e in experiments)
    partly = sum(e.decision == "partly promoted" for e in experiments)
    return tile_row(
        [
            (
                f"{scores[newest]['main']['log_loss']:.3f}",
                f"log loss on {n_main} matches at majors; "
                f"{scores[baseline]['main']['log_loss']:.3f} for a plain Elo rating",
            ),
            (
                f"{gain['gain']:.3f}",
                "lower than the plain Elo rating; 95% interval "
                f"{gain['low']:.3f} to {gain['high']:.3f}",
            ),
            (f"{n_all:,}", "past matches forecast with only the results before them"),
            (
                str(len(experiments)),
                f"experiments; {promoted} changed the forecast, {partly} more in part",
            ),
        ]
    )


def render_home(data: dict, before: dict, validation: dict, experiments: list["Experiment"]) -> str:
    """The event in short, for its card on the home page: where the tournament stands, the
    title favourites, and the evidence behind the model."""
    final = before["rounds"][-1]["name"]
    favourite = max(before["players"], key=lambda p: p["chances"][final])
    lead = f"**{stage(data).capitalize()}.** "
    if data["results"]:
        rows = team_rows(data)
        out = {r["loser"] for r in data["results"]}
        still_in = sum(row.player["name"] not in out for row in rows)
        lead += (
            f"{len(data['results'])} of {len(data['players']) - 1} matches played; "
            f"{still_in} of my {len(rows)} picks are still in, with "
            f"{sum(row.points for row in rows):g} Scorito points so far. "
            "Title probabilities as forecast before the first match:"
        )
    else:
        lead += (
            f"{escape(favourite['name'])} has the highest title probability, "
            f"{pct(favourite['chances'][final])}."
        )
    return fragment(
        lead,
        title_chances(before, top=5),
        preview_note(before),
        "**The rating model, tested before use**",
        evidence_tiles(validation, experiments),
    )
