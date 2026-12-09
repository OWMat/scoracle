"""Figures for the darts method pages, drawn as inline SVG.

Inline SVG (rather than an image file) lets the figures use the page's colours, so they
follow light and dark mode, and needs no plotting library. Each figure is a function that
returns one <figure> element; `FIGURES` maps a name to it, and site_pages.py writes each to
website/darts-2026/_generated/figure-<name>.md.

The validation figures read events/darts-2026/reports/darts-validation.json, written by
scripts/darts/validation_report.py from the walk-forward test. The probability curves are
computed with the model's own match maths.
"""

import csv
import math
from collections.abc import Callable, Sequence
from html import escape
from pathlib import Path

from site_html import FROZEN

from scoracle.sports.darts.elo import EloConfig
from scoracle.sports.darts.match import MatchFormat, match_win_probability
from scoracle.sports.darts.odds import implied_probability, normalised_probability

# The leg scale sigma used on the method pages (fitted by maximum likelihood, experiment 002).
LEG_SCALE = 1508

MODEL_NAMES = {"plain": "Plain Elo"}  # the versions are named as they are

WIDTH = 640  # default; the pipeline diagram is wider
FONT = 'font-family="var(--sc-font-ui)" font-size="12"'


class Axis:
    """A linear map from data values to pixels."""

    def __init__(self, low: float, high: float, start: float, end: float) -> None:
        self.low, self.high, self.start, self.end = low, high, start, end

    def __call__(self, value: float) -> float:
        share = (value - self.low) / (self.high - self.low)
        return self.start + share * (self.end - self.start)


def svg(height: float, body: Sequence[str], label: str, width: int = WIDTH) -> str:
    return (
        f'<svg class="sc-fig" viewBox="0 0 {width} {height}" role="img" '
        f'aria-label="{escape(label)}" {FONT}>' + "".join(body) + "</svg>"
    )


def figure(svg_html: str, caption: str) -> str:
    return f'<figure class="sc-figure">{svg_html}<figcaption>{caption}</figcaption></figure>'


def text(x: float, y: float, content: str, anchor: str = "start", cls: str = "") -> str:
    css = f' class="{cls}"' if cls else ""
    return f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}"{css}>{escape(content)}</text>'


def line(x1: float, y1: float, x2: float, y2: float, cls: str) -> str:
    return f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" class="{cls}"/>'


def x_ticks(axis: Axis, values: Sequence[float], y: float, top: float, fmt: str) -> list[str]:
    parts = []
    for value in values:
        x = axis(value)
        parts.append(line(x, top, x, y, "grid"))
        parts.append(text(x, y + 16, format(value, fmt), "middle", "tick"))
    return parts


def y_ticks(axis: Axis, values: Sequence[float], x0: float, x1: float, fmt: str) -> list[str]:
    parts = []
    for value in values:
        y = axis(value)
        parts.append(line(x0, y, x1, y, "grid"))
        parts.append(text(x0 - 8, y + 4, format(value, fmt), "end", "tick"))
    return parts


# --- figures ----------------------------------------------------------------------------------


def match_probability(report: dict) -> str:
    """P(match) against the rating difference, for one leg and each World Championship
    format."""
    left, right, top, bottom, height = 56, 560, 16, 300, 340
    x = Axis(0, 400, left, right)
    y = Axis(0.5, 1.0, bottom, top)
    curves = [("one leg", None, 1), *((f"first to {s} sets", s, s) for s in (3, 4, 5, 6, 7))]
    body = [
        *x_ticks(x, range(0, 401, 100), bottom, top, "d"),
        *y_ticks(y, [0.5, 0.6, 0.7, 0.8, 0.9, 1.0], left, right, ".0%"),
    ]
    label_ys: list[tuple[float, str]] = []
    for index, (label, sets, _) in enumerate(curves):
        points = []
        for gap in range(0, 401, 5):
            p_leg = 1 / (1 + 10 ** (-gap / LEG_SCALE))
            p = (
                p_leg
                if sets is None
                else match_win_probability(p_leg, MatchFormat(sets_to_win=sets))
            )
            points.append(f"{x(gap):.1f},{y(p):.1f}")
        level = 3 + index if sets else 0
        stroke = "var(--sc-muted)" if sets is None else f"var(--sc-h{min(level, 7)})"
        dash = ' stroke-dasharray="4 3"' if sets is None else ""
        body.append(
            f'<polyline points="{" ".join(points)}" fill="none" stroke="{stroke}" '
            f'stroke-width="2"{dash}/>'
        )
        label_ys.append((float(points[-1].split(",")[1]), label))
    # Labels at the curve ends, pushed apart where the curves converge.
    placed: list[float] = []
    for end_y, label in sorted(label_ys, key=lambda item: -item[0]):
        y_pos = min(end_y, placed[-1] - 13) if placed else end_y
        placed.append(y_pos)
        body.append(text(right + 6, y_pos + 4, label, cls="label"))
    body += [
        text((left + right) / 2, height - 6, "rating difference (Elo points)", "middle", "axis"),
        f'<text transform="translate(14 {(top + bottom) / 2}) rotate(-90)" text-anchor="middle" '
        'class="axis">chance the stronger player wins</text>',
    ]
    return figure(
        svg(height, body, "Win probability against rating difference for each match format"),
        "Chance that the higher-rated player wins a single leg and a match in each World "
        f"Championship format, by rating difference (σ = {LEG_SCALE} in the leg formula). "
        "The same edge per leg grows with the length of the match.",
    )


def calibration(report: dict) -> str:
    """Reliability diagram: predicted against observed, with 95% binomial intervals."""
    left, right, top, bottom, height = 56, 600, 16, 330, 370
    x = Axis(0.5, 1.0, left, right)
    y = Axis(0.5, 1.0, bottom, top)
    ticks = [0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
    body = [
        *x_ticks(x, ticks, bottom, top, ".0%"),
        *y_ticks(y, ticks, left, right, ".0%"),
        line(x(0.5), y(0.5), x(1.0), y(1.0), "diagonal"),
    ]
    n_all = report["matches"]["all"]
    for row in report["calibration"]:
        band, n, predicted, observed = row["band"], row["matches"], row["predicted"], row["won"]
        half = 1.96 * math.sqrt(observed * (1 - observed) / n)
        cx, cy = x(predicted), y(observed)
        tip = (
            f"{band}: {n:,} matches, predicted {predicted:.1%}, won {observed:.1%} "
            f"(95% interval {observed - half:.1%} to {observed + half:.1%})"
        )
        body += [
            f"<g><title>{escape(tip)}</title>",
            line(cx, y(observed - half), cx, y(observed + half), "whisker"),
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{2.5 + math.sqrt(n) / 12:.1f}" '
            'class="dot"/></g>',
        ]
    body += [
        text(x(0.97), y(0.985) - 6, "perfect calibration", "end", "note"),
        text(
            (left + right) / 2,
            height - 6,
            "predicted probability of the favourite",
            "middle",
            "axis",
        ),
        f'<text transform="translate(14 {(top + bottom) / 2}) rotate(-90)" text-anchor="middle" '
        'class="axis">observed win rate</text>',
    ]
    return figure(
        svg(height, body, f"Calibration of the model on {n_all:,} test matches"),
        f"Calibration of {FROZEN} on the {n_all:,} test matches. Each point is a band of "
        "predicted probabilities, with its size proportional to the number of matches; the bar "
        "shows the 95% interval of the observed win rate.",
    )


def log_loss(report: dict) -> str:
    """Mean log loss per model version, on the two test sets."""
    rows = [
        (MODEL_NAMES.get(name, name), scores["main"]["log_loss"], scores["all"]["log_loss"])
        for name, scores in report["models"].items()
    ]
    n_main, n_all = report["matches"]["main"], report["matches"]["all"]
    left, right, top, height = 110, 600, 34, 250
    row = 34
    bottom = top + row * len(rows)
    x = Axis(0.61, 0.65, left, right)
    body = [*x_ticks(x, [0.61, 0.62, 0.63, 0.64, 0.65], bottom, top - 10, ".2f")]
    for index, (name, majors, overall) in enumerate(rows):
        cy = top + row * index + row / 2 - 10
        body += [
            text(left - 10, cy + 4, name, "end", "label"),
            line(x(min(majors, overall)), cy, x(max(majors, overall)), cy, "link"),
            f'<circle cx="{x(overall):.1f}" cy="{cy:.1f}" r="5" class="dot-hollow">'
            f"<title>{escape(name)}: {overall:.4f} on all {n_all:,} matches</title></circle>",
            f'<circle cx="{x(majors):.1f}" cy="{cy:.1f}" r="5" class="dot">'
            f"<title>{escape(name)}: {majors:.4f} on the {n_main} major matches</title></circle>",
        ]
    legend_y = 14
    body += [
        f'<circle cx="{left + 6}" cy="{legend_y - 4}" r="5" class="dot"/>',
        text(left + 16, legend_y, f"majors + World Championship ({n_main})", cls="label"),
        f'<circle cx="{left + 250}" cy="{legend_y - 4}" r="5" class="dot-hollow"/>',
        text(left + 260, legend_y, f"all tour-level matches ({n_all:,})", cls="label"),
        text((left + right) / 2, height - 6, "mean log loss (lower is better)", "middle", "axis"),
    ]
    return figure(
        svg(height, body, "Log loss per model version"),
        "Mean log loss of each model version in the walk-forward test. A forecast of 50% for "
        "every match would score 0.693, far to the right of the range shown.",
    )


def bootstrap(report: dict) -> str:
    """Bootstrap intervals of the log-loss gain between model versions."""
    comparisons = report["bootstrap"]["comparisons"]
    left, right, top, height = 150, 600, 16, 215
    row = 40
    bottom = top + row * len(comparisons)
    x = Axis(-0.01, 0.04, left, right)
    body = [
        *x_ticks(x, [-0.01, 0.0, 0.01, 0.02, 0.03, 0.04], bottom, top, "+.2f"),
        line(x(0), top, x(0), bottom, "zero"),
    ]
    for index, c in enumerate(comparisons):
        name = f"{MODEL_NAMES.get(c['new'], c['new'])} vs {MODEL_NAMES.get(c['old'], c['old'])}"
        cy = top + row * index + row / 2
        tip = (
            f"{name}: gain {c['gain']:+.4f}, 95% interval {c['low']:+.4f} to {c['high']:+.4f}, "
            f"newer model better in {c['share_better']:.0%} of resamples"
        )
        body += [
            text(left - 10, cy + 4, name, "end", "label"),
            f"<g><title>{escape(tip)}</title>",
            line(x(c["low"]), cy, x(c["high"]), cy, "whisker"),
            f'<circle cx="{x(c["gain"]):.1f}" cy="{cy:.1f}" r="5" class="dot"/></g>',
        ]
    body.append(
        text((left + right) / 2, height - 6, "improvement in mean log loss", "middle", "axis")
    )
    resamples, n_main = report["bootstrap"]["resamples"], report["matches"]["main"]
    return figure(
        svg(height, body, "Bootstrap intervals of the improvement between model versions"),
        f"Improvement in mean log loss on the {n_main} major matches, with 95% intervals from "
        f"{resamples:,} bootstrap resamples. Right of the dashed line, the newer model is better.",
    )


# --- the forecast pipeline (how it works) -----------------------------------------------------

# (number, title lines, what comes out, link, external input entering here or None)
STEPS = [
    (1, ["Match data"], "31,000 matches", None, "DartsAPI results"),
    (2, ["Elo ratings"], "a rating each", "ratings.html", None),
    (3, ["Match", "probability"], "P(A beats B)", "match-probability.html", None),
    (4, ["Market odds"], "model + market", "market-odds.html", "bookmaker prices"),
    (5, ["Simulation"], "P(win) per round", "simulation.html", "the draw"),
    (
        6,
        ["Team and", "captain"],
        "the entry",
        "simulation.html#choosing-the-team",
        "Scorito points table",
    ),
]


def pipeline(report: dict) -> str:
    """The six steps as a flow: inputs above, the two groups below, the loop per round."""
    del report  # the diagram does not depend on the measured results
    box_w, gap, box_y, box_h = 118, 22, 62, 96
    pill_y, pill_h = 10, 24
    body = [
        '<defs><marker id="sc-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
        'markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" '
        'class="arrowhead"/></marker></defs>'
    ]
    for index, (number, title, output, href, source) in enumerate(STEPS):
        x = index * (box_w + gap)
        cx = x + box_w / 2
        model = number <= 2
        if source:
            body += [
                f'<rect x="{x + 4}" y="{pill_y}" width="{box_w - 8}" height="{pill_h}" rx="12" '
                'class="pill"/>',
                text(cx, pill_y + 16, source, "middle", "pill-text"),
                f'<line x1="{cx}" y1="{pill_y + pill_h}" x2="{cx}" y2="{box_y - 2}" '
                'class="flow" marker-end="url(#sc-arrow)"/>',
            ]
        box = [
            f'<rect x="{x}" y="{box_y}" width="{box_w}" height="{box_h}" rx="10" '
            f'class="{"box-model" if model else "box"}"/>',
            text(x + 12, box_y + 20, f"STEP {number}", cls="step-n"),
            *(
                text(x + 12, box_y + 40 + 16 * line_no, line_text, cls="step-title")
                for line_no, line_text in enumerate(title)
            ),
            text(x + 12, box_y + box_h - 12, f"→ {output}", cls="step-out"),
        ]
        if href:
            body.append(f'<a href="{href}" class="step-link">' + "".join(box) + "</a>")
        else:
            body += box
        if index < len(STEPS) - 1:
            y = box_y + box_h / 2
            body.append(
                f'<line x1="{x + box_w + 2}" y1="{y}" x2="{x + box_w + gap - 2}" y2="{y}" '
                'class="flow" marker-end="url(#sc-arrow)"/>'
            )
    # The two groups, bracketed under the boxes.
    bracket_y = box_y + box_h + 14
    for first, last, label in (
        (0, 1, f"RATING MODEL · frozen {FROZEN}"),
        (2, 5, "FORECAST · rebuilt after every round"),
    ):
        x0, x1 = first * (box_w + gap) + 4, last * (box_w + gap) + box_w - 4
        body += [
            f'<path d="M{x0},{bracket_y - 6} V{bracket_y} H{x1} V{bracket_y - 6}" '
            'class="bracket"/>',
            text(
                (x0 + x1) / 2 if first else x0 + 2,
                bracket_y + 16,
                label,
                "middle" if first else "start",
                "group",
            ),
        ]
    # The loop: after every round the results go back into the ratings.
    loop_y = bracket_y + 46
    start_x = 5 * (box_w + gap) + box_w / 2
    end_x = 1 * (box_w + gap) + box_w - 20
    body += [
        f'<path d="M{start_x},{box_y + box_h + 2} V{bracket_y - 8} M{start_x},{bracket_y + 24} '
        f'V{loop_y} H{end_x} V{bracket_y + 24} M{end_x},{bracket_y - 8} V{box_y + box_h + 2}" '
        'class="loop" marker-end="url(#sc-arrow)"/>',
        text(
            (start_x + end_x) / 2,
            loop_y + 16,
            "after every round: results into the ratings, new odds, steps 3–6 again",
            "middle",
            "loop-text",
        ),
    ]
    height = loop_y + 26
    return (
        f'<figure class="sc-figure sc-pipeline">{svg(height, body, "The six steps", 820)}</figure>'
    )


# --- the model's history (experiments page) ---------------------------------------------------

# What changed in each version, in two short lines under the axis. A version without an
# entry (a future v1.4) is drawn without a note.
VERSION_NOTES = {
    "plain": ["start 1500,", "K 32 / 24"],
    "v1": ["K by event type,", "inactivity decline"],
    "v1.1": ["batch-fit", "starting ratings"],
    "v1.2": ["margin of", "victory"],
    "v1.3.1": ["lower K for", "top players"],
}


def version_steps(report: dict) -> str:
    """Log loss on majors and the World Championship, version by version, as a staircase."""
    rows = [(name, scores["main"]["log_loss"]) for name, scores in report["models"].items()]
    left, right, top, bottom, height = 56, 620, 24, 190, 262
    low = math.floor(min(v for _, v in rows) * 100) / 100
    high = math.ceil(max(v for _, v in rows) * 100) / 100
    y = Axis(low, high, bottom, top)
    step = (right - left - 40) / len(rows)
    xs = [left + 30 + step * i for i in range(len(rows))]
    ticks = [low + 0.01 * i for i in range(round((high - low) * 100) + 1)]
    body = [*y_ticks(y, ticks, left, right, ".2f")]
    path = f"M{xs[0]:.1f},{y(rows[0][1]):.1f}"
    for x_pos, (_, value) in zip(xs[1:], rows[1:], strict=True):
        path += f" H{x_pos:.1f} V{y(value):.1f}"
    path += f" H{xs[-1] + step * 0.6:.1f}"
    body.append(f'<path d="{path}" fill="none" class="whisker"/>')
    for x_pos, (name, value) in zip(xs, rows, strict=True):
        body += [
            f'<circle cx="{x_pos:.1f}" cy="{y(value):.1f}" r="5" class="dot ring">'
            f"<title>{escape(MODEL_NAMES.get(name, name))}: {value:.4f}</title></circle>",
            text(x_pos + 8, y(value) - 8, f"{value:.4f}", cls="label strong"),
            text(x_pos, bottom + 20, MODEL_NAMES.get(name, name), cls="label strong"),
            *(
                text(x_pos, bottom + 36 + 13 * i, note, cls="tick")
                for i, note in enumerate(VERSION_NOTES.get(name, []))
            ),
        ]
    n_main = report["matches"]["main"]
    return figure(
        svg(height, body, "Log loss per model version, as steps"),
        f"Mean log loss on the {n_main} matches at majors and the World Championship in the "
        "walk-forward test (lower is better), for a plain Elo rating and each released "
        "version, with the change that version introduced.",
    )


# --- figures that follow from the model's settings (method pages) -----------------------------

# The worked example on the market odds page: decimal odds for the favourite and the outsider.
EXAMPLE_ODDS = (1.08, 8.00)
# Simulated tournaments per forecast (the default of scripts/darts/darts_forecast.py).
N_SIMULATIONS = 100_000


def margin_removal(report: dict) -> str:
    """The example prices under the three conversions: where the margin is taken from."""
    del report
    fav, out = EXAMPLE_ODDS
    shin = implied_probability(fav, out)
    normalised = normalised_probability(fav, out)
    rows = [
        ("Implied by the prices", 1 / fav, 1 / out),
        ("Normalisation", normalised, 1 - normalised),
        ("Shin's method", shin, 1 - shin),
    ]
    left, right, top, row, height = 150, 600, 30, 46, 190
    x = Axis(0.0, 1.1, left, right)
    bottom = top + row * len(rows)
    body = [
        line(x(1.0), top - 14, x(1.0), bottom - 8, "zero"),
        text(x(1.0), top - 18, "100%", "middle", "tick"),
    ]
    for index, (name, p_fav, p_out) in enumerate(rows):
        y0 = top + row * index
        split = x(p_fav)
        body += [
            text(left - 10, y0 + 13, name, "end", "label"),
            f'<rect x="{left}" y="{y0}" width="{split - left - 1:.1f}" height="18" rx="3" '
            f'class="bar"><title>{name}: favourite {p_fav:.1%}</title></rect>',
            f'<rect x="{split + 1:.1f}" y="{y0}" width="{x(p_fav + p_out) - split - 1:.1f}" '
            f'height="18" rx="3" class="bar light"><title>{name}: outsider {p_out:.1%}</title>'
            "</rect>",
            text(left + 2, y0 + 32, f"favourite {p_fav:.1%}", cls="tick"),
            text(x(p_fav + p_out), y0 + 32, f"outsider {p_out:.1%}", "end", "tick"),
        ]
    return figure(
        svg(height, body, "The example prices under three ways of removing the margin"),
        f"Decimal odds of {fav:.2f} and {out:.2f} read as probabilities. The implied "
        f"probabilities sum to {1 / fav + 1 / out:.1%}; normalisation and Shin's method both "
        "bring the sum to 100%, and differ in how much of the margin they take from the "
        "outsider.",
    )


def inactivity(report: dict) -> str:
    """The share of a rating's distance to the outsider level that is left after a break."""
    del report
    config = EloConfig()
    grace, half_life = config.inactivity_grace_days, config.inactivity_half_life_days
    left, right, top, bottom, height = 56, 600, 16, 220, 262
    days = 720
    x = Axis(0, days, left, right)
    y = Axis(0.0, 1.0, bottom, top)
    points = " ".join(
        f"{x(day):.1f},{y(config.after_break(1.0, day, target=0.0)):.1f}"
        for day in range(0, days + 1, 5)
    )
    marked = grace + half_life
    body = [
        *x_ticks(x, range(0, days + 1, 120), bottom, top, "d"),
        *y_ticks(y, [0.0, 0.25, 0.5, 0.75, 1.0], left, right, ".0%"),
        f'<polyline points="{points}" fill="none" class="whisker"/>',
        f'<circle cx="{x(marked):.1f}" cy="{y(0.5):.1f}" r="5" class="dot ring"/>',
        text(
            x(marked) + 10,
            y(0.5) - 6,
            f"half the distance left after {marked:.0f} days",
            cls="label",
        ),
        text(x(grace) + 34, y(1.0) + 6, f"no change in the first {grace} days", cls="label"),
        text((left + right) / 2, height - 6, "days since the last match", "middle", "axis"),
        f'<text transform="translate(14 {(top + bottom) / 2}) rotate(-90)" text-anchor="middle" '
        'class="axis">distance to the newcomer level</text>',
    ]
    return figure(
        svg(height, body, "Rating decline during a break"),
        f"A rating is unchanged for {grace} days without a match; after that its distance to "
        f"the newcomer level halves every {half_life:.0f} days.",
    )


def simulation_error(report: dict) -> str:
    """Standard error of a simulated probability against the number of simulated tournaments."""
    del report
    p = 0.30
    left, right, top, bottom, height = 56, 600, 16, 200, 242
    x = Axis(2, 6, left, right)  # log10 of the number of runs
    y = Axis(0.0, 5.0, bottom, top)

    def error(runs: float) -> float:
        return 100 * math.sqrt(p * (1 - p) / runs)

    points = " ".join(
        f"{x(exp / 20):.1f},{y(error(10 ** (exp / 20))):.1f}" for exp in range(40, 121)
    )
    body = [*y_ticks(y, [0, 1, 2, 3, 4, 5], left, right, "d")]
    for power in range(2, 7):
        body += [
            line(x(power), top, x(power), bottom, "grid"),
            text(x(power), bottom + 16, f"{10**power:,}", "middle", "tick"),
        ]
    used = math.log10(N_SIMULATIONS)
    body += [
        f'<polyline points="{points}" fill="none" class="whisker"/>',
        f'<circle cx="{x(used):.1f}" cy="{y(error(N_SIMULATIONS)):.1f}" r="5" class="dot ring"/>',
        text(
            x(used),
            y(error(N_SIMULATIONS)) - 12,
            f"{N_SIMULATIONS:,} runs: {error(N_SIMULATIONS):.3f}",
            "middle",
            "label",
        ),
        text(
            (left + right) / 2,
            height - 6,
            "simulated tournaments (logarithmic scale)",
            "middle",
            "axis",
        ),
        f'<text transform="translate(14 {(top + bottom) / 2}) rotate(-90)" text-anchor="middle" '
        'class="axis">standard error (percentage points)</text>',
    ]
    return figure(
        svg(height, body, "Standard error of a simulated probability by number of runs"),
        f"Standard error of a simulated probability of {p:.0%}, "
        "√(p(1 − p) / n), against the number of simulated tournaments n. Ten times as many "
        "runs reduce it by a factor √10 ≈ 3.2.",
    )


# --- Elo rank against the Order of Merit (ratings page) ---------------------------------------


def rank_scatter(data: dict, ranking_csv: Path, labels: int = 8) -> str:
    """Every tournament player by Order of Merit position and Elo rank, on logarithmic axes
    (a difference of ten places means more at the top than at the bottom)."""
    with ranking_csv.open(encoding="utf-8", newline="") as handle:
        elo_rank = {row["player"]: int(row["rank"]) for row in csv.DictReader(handle)}
    players = [
        (p, int(p["world_rank"]), elo_rank[p["name"]])
        for p in data["players"]
        if p["world_rank"] and p["name"] in elo_rank
    ]
    if not players:
        return ""
    # Each axis runs to the next power of two above its own largest rank.
    x_power = math.ceil(math.log2(max(world for _, world, _ in players)))
    y_power = math.ceil(math.log2(max(elo for _, _, elo in players)))
    left, right, top, bottom, height = 56, 600, 16, 460, 502
    x = Axis(0, x_power, left, right)
    y = Axis(0, y_power, top, bottom)
    body = []
    for power in range(x_power + 1):
        body += [
            line(x(power), top, x(power), bottom, "grid"),
            text(x(power), bottom + 16, str(2**power), "middle", "tick"),
        ]
    for power in range(y_power + 1):
        body += [
            line(left, y(power), right, y(power), "grid"),
            text(left - 8, y(power) + 4, str(2**power), "end", "tick"),
        ]
    shared = min(x_power, y_power)
    body += [
        line(x(0), y(0), x(shared), y(shared), "diagonal"),
        text(right - 6, top + 14, "higher in the Elo ranking", "end", "note"),
        text(left + 8, bottom - 8, "lower in the Elo ranking", cls="note"),
    ]

    def distance(item: tuple[dict, int, int]) -> float:
        return abs(math.log2(item[1] / item[2]))

    named = {p["name"] for p, _, _ in sorted(players, key=distance, reverse=True)[:labels]}
    labels_on_top: list[str] = []  # drawn after every point, so no point covers a name
    for p, world, elo in sorted(players, key=lambda item: item[0]["in_team"]):
        cx, cy = x(math.log2(world)), y(math.log2(elo))
        tip = f"{p['name']}: Order of Merit {world}, Elo rank {elo} (rating {p['elo']})"
        body.append(
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4" '
            f'class="dot ring{" pick" if p["in_team"] else ""}"><title>{escape(tip)}</title>'
            "</circle>"
        )
        if p["name"] in named:
            labels_on_top.append(
                text(cx + 8, cy + 4, p["name"].split(" ", 1)[-1], cls="label halo")
            )
    body += [
        *labels_on_top,
        text((left + right) / 2, height - 6, "Order of Merit position", "middle", "axis"),
        f'<text transform="translate(14 {(top + bottom) / 2}) rotate(-90)" text-anchor="middle" '
        'class="axis">Elo rank</text>',
    ]
    return figure(
        svg(height, body, "Elo rank against Order of Merit position"),
        f"The {len(players)} tournament players with a place in both rankings, on logarithmic "
        "axes. On the dashed line a player has the same place in both. An orange point is a "
        f"player in my team; the {labels} largest differences are named, and pointing at a "
        "point gives the player.",
    )


FIGURES: dict[str, Callable[[dict], str]] = {
    "pipeline": pipeline,
    "match-probability": match_probability,
    "calibration": calibration,
    "log-loss": log_loss,
    "bootstrap": bootstrap,
    "version-steps": version_steps,
    "margin-removal": margin_removal,
    "inactivity": inactivity,
    "simulation-error": simulation_error,
}
