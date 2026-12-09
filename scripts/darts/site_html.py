"""Shared building blocks for the darts pages: wrapping HTML for Pandoc, percentages, the
status note, labels, filter buttons and number tiles. Every site_*.py module builds on this
one; site_pages.py explains how the fragments reach the pages."""

from html import escape

from scoracle.sports.darts.forecast import MODEL_VERSION

# The frozen rating model as the site names it, e.g. "v1.3.1".
FROZEN = MODEL_VERSION.removeprefix("darts-elo-")

ROUND_LABELS = {
    "R1": "Round 1",
    "R2": "Round 2",
    "R3": "Round 3",
    "R4": "Round 4",
    "QF": "Quarter-finals",
    "SF": "Semi-finals",
    "F": "Final",
}
# Heatmap bins: chance of winning a round, lower edge of each colour step.
HEAT_EDGES = [0.01, 0.05, 0.10, 0.25, 0.50, 0.75, 0.90]


def raw(html: str) -> str:
    """HTML that Pandoc must pass through as it is."""
    return f"```{{=html}}\n{html}\n```"


def fragment(*blocks: str) -> str:
    """Markdown blocks (raw HTML already wrapped), separated by blank lines."""
    return "\n\n".join(block for block in blocks if block) + "\n"


def pct(p: float) -> str:
    if p <= 0:
        return "–"
    return f"{p:.0%}" if p >= 0.095 else f"{p:.1%}"


def preview_note(data: dict) -> str:
    """One bordered line: what the numbers are based on. A placeholder draw gets a label, so
    nobody takes the numbers for the real draw."""
    parts = []
    label = ""
    if data["placeholder_draw"]:
        label = '<span class="sc-badge warn">Placeholder draw</span> '
        parts.append("the real draw is not out yet, so matchups will change")
    priced = data.get("priced_matches", 0)
    if priced:
        parts.append(
            f"Elo model plus bookmaker odds for {priced} matches "
            f"(market weight {data.get('market_weight', 0):.0%})"
        )
    else:
        parts.append("Elo model only, no bookmaker odds yet")
    parts.append(f"model {data['model_version']}")
    parts.append(stage(data))
    return raw(f'<p class="sc-note sc-status">{label}{escape(" · ".join(parts))}</p>')


def stage(data: dict) -> str:
    """Where the tournament stood when this forecast was made. Deliberately no date or time:
    the site shows the stage of the tournament, not when the pipeline ran."""
    played: dict[str, int] = {}
    for result in data["results"]:
        played[result["round"]] = played.get(result["round"], 0) + 1
    if not played:
        return "forecast before the first match"
    matches_in_round = len(data["players"]) // 2
    last = None
    for round_info in data["rounds"]:
        name = round_info["name"]
        if played.get(name, 0) == 0:
            break
        last = (name, played[name] == matches_in_round)
        matches_in_round //= 2
    name, complete = last
    label = ROUND_LABELS[name].lower()
    return f"forecast after {label}" if complete else f"forecast during {label}"


def pick_dot(player: dict) -> str:
    return '<span class="sc-dot" title="my pick"></span>' if player["in_team"] else ""


def data_tag(player: dict) -> str:
    """A small label for a player the model has seen fewer than 30 matches of."""
    if not player.get("little_data"):
        return ""
    return (
        ' <span class="sc-tag" title="Fewer than 30 matches in the data: rated at the outsider '
        'level, so the forecast leans on bookmaker odds here">few matches</span>'
    )


def filters(buttons: list[tuple[str, str]]) -> str:
    """Buttons that choose a group of rows, and a search box (see assets/scoracle.js)."""
    html = "".join(
        f'<button data-show="{key}" aria-pressed="{str(i == 0).lower()}">{escape(label)}</button>'
        for i, (key, label) in enumerate(buttons)
    )
    return (
        f'<div class="sc-filters" role="group" aria-label="Which players to show">{html}'
        '<input type="search" placeholder="Find a player" aria-label="Find a player"></div>'
    )


def heat_level(p: float) -> int:
    return sum(p >= edge for edge in HEAT_EDGES)


def tile_row(numbers: list[tuple[str, str]]) -> str:
    html = "".join(
        f'<div class="sc-tile"><b>{escape(number)}</b><span>{escape(label)}</span></div>'
        for number, label in numbers
    )
    return raw(f'<div class="sc-tiles">{html}</div>')
