"""The method pages: the validation tables (from reports/darts-validation.json), the model
card copied from the event's docs, and one page per experiment write-up."""

import os
import re
import shutil
from dataclasses import dataclass
from html import escape
from pathlib import Path

from event import EVENT, SITE_FOLDER
from site_html import FROZEN, raw

from scoracle.games.rules import load_rules

# Existing documents that are published as they are: source -> page that includes them.
COPIED_DOCS = {
    EVENT / "docs" / "darts-model.md": "method/model-card.qmd",
}
# Every experiment write-up (NNN-name/README.md) becomes a page of its own, generated on each
# build into this folder (not in git). A link to any other file in the experiments folder
# (its README, the code of an experiment) goes to the overview page.
EXPERIMENTS = EVENT / "experiments"
EXPERIMENT_PAGES = "method/experiments"
EXPERIMENTS_ON_SITE = (EXPERIMENTS, "method/experiments.qmd")
MARKDOWN_LINK = re.compile(r"(?<!!)\[([^\]]+)\]\(([^)\s]+)\)")


# --- validation (from reports/darts-validation.json) ------------------------------------------

MODEL_LABELS = {
    "plain": "Plain Elo (start 1500, $K$ 32 / 24)",
    "v1": "v1: $K$ by event type, inactivity decline",
    "v1.1": "v1.1: batch-fit starting ratings",
    "v1.2": "v1.2: margin of victory",
    "v1.3.1": "v1.3.1: lower $K$ for top players",
}
SHORT_LABELS = {"plain": "plain Elo"}  # in running text; the versions are named as they are


def short(model: str) -> str:
    return SHORT_LABELS.get(model, model)


def signed(value: float) -> str:
    return f"{value:.3f}".replace("-", "−")


def render_validation_tables(report: dict) -> dict[str, str]:
    """The tables of the validation page, as Markdown tables (styled like the other pages)."""
    n_main, n_all = report["matches"]["main"], report["matches"]["all"]
    versions = [
        f"| Model | Majors + World Championship ({n_main}) | All tour-level matches "
        f"({n_all:,}) | Favourite won (majors) |",
        "|---|---|---|---|",
        "| 50% for every match | 0.693 | 0.693 | – |",
    ]
    for name, scores in report["models"].items():
        bold = "**" if name == FROZEN else ""
        versions.append(
            f"| {bold}{MODEL_LABELS[name]}{bold} | {bold}{scores['main']['log_loss']:.4f}{bold} | "
            f"{bold}{scores['all']['log_loss']:.4f}{bold} | "
            f"{scores['main']['favourite_won']:.1%} |"
        )
    gains = [
        "| Comparison | Improvement | 95% interval | Newer model better in |",
        "|---|---|---|---|",
    ]
    for c in report.get("bootstrap", {}).get("comparisons", []):
        gains.append(
            f"| {short(c['new'])} against {short(c['old'])} | {signed(c['gain'])} "
            f"| {signed(c['low'])} to {signed(c['high'])} | {c['share_better']:.0%} of resamples |"
        )
    bands = [
        "| Model says | Matches | Mean prediction | Favourite won |",
        "|---|---|---|---|",
    ]
    for row in report.get("calibration", []):
        bands.append(
            f"| {row['band']} | {row['matches']:,} | {row['predicted']:.1%} | {row['won']:.1%} |"
        )
    return {
        "validation-versions.md": "\n".join(versions) + "\n",
        "validation-bootstrap.md": "\n".join(gains) + "\n",
        "validation-calibration.md": "\n".join(bands) + "\n",
    }


# --- Scorito's rules (from the event's rules file) --------------------------------------------

ROUND_NAMES = {
    "R1": "Round 1",
    "R2": "Round 2",
    "R3": "Round 3",
    "R4": "Round 4",
    "QF": "Quarter-final",
    "SF": "Semi-final",
    "F": "Final",
}


def render_rules(rules_file: Path) -> str:
    """The points table (with the captain multiplier) and the category sizes, as markdown
    tables. Drawn from the same file the forecast reads, so the page cannot drift from it."""
    rules = load_rules(rules_file)
    categories = rules.get("categories")
    points = rules.get("points_per_round")
    multiplier = rules.get("captain_multiplier")
    sizes = rules.get("players_per_category")
    header = "| Win in | " + " | ".join(categories) + " | Captain |"
    align = "|---|" + "---:|" * len(categories) + "---:|"
    rows = [
        f"| {ROUND_NAMES[r]} | "
        + " | ".join(str(points[r][c]) for c in categories)
        + f" | × {multiplier[r]} |"
        for r in rules.get("rounds")
    ]
    team = (
        "| Category | "
        + " | ".join(categories)
        + " | Team |\n"
        + "|---|"
        + "---:|" * (len(categories) + 1)
        + "\n"
        + "| Players | "
        + " | ".join(str(sizes[c]) for c in categories)
        + f" | {rules.get('team_size')} |"
    )
    return "\n".join([header, align, *rows]) + "\n\n" + team + "\n"


# --- existing documents -----------------------------------------------------------------------


def localise_links(
    text: str,
    source: Path,
    target: str,
    copied: dict[Path, str],
    experiments: tuple[Path, str] | None = None,
) -> str:
    """Point links between copied documents at their new place; a link to a file that is
    not on the site (source code, an internal note) becomes plain text. With `experiments`
    (folder, page), a link to any file in that folder goes to that page."""

    def swap(found: re.Match) -> str:
        label, href = found.groups()
        if href.startswith(("http://", "https://", "mailto:", "#")):
            return found.group(0)
        path, _, anchor = href.partition("#")
        linked = (source.parent / path).resolve()
        new_place = copied.get(linked)
        if new_place is None and experiments and experiments[0].resolve() in linked.parents:
            new_place, anchor = experiments[1], ""
        if new_place is None:
            return label
        relative = os.path.relpath(new_place, Path(target).parent).replace(os.sep, "/")
        return f"[{label}]({relative}{'#' + anchor if anchor else ''})"

    return MARKDOWN_LINK.sub(swap, text)


def copied_doc(source: Path, target: str) -> str:
    """A document as published: links localised, its own title dropped (the page has one),
    and headings one level down so they nest under the page title."""
    copied = {s.resolve(): t for s, t in (COPIED_DOCS | experiment_targets()).items()}
    text = localise_links(
        source.read_text(encoding="utf-8"), source, target, copied, EXPERIMENTS_ON_SITE
    )
    lines = text.splitlines()
    if lines and lines[0].startswith("# "):
        lines = lines[1:]
    return "\n".join(lines).strip() + "\n"


def experiment_targets(folder: Path = EXPERIMENTS) -> dict[Path, str]:
    """Experiment write-up -> its page on the site, e.g. method/experiments/008-....qmd."""
    return {
        source: f"{EXPERIMENT_PAGES}/{source.parent.name}.qmd"
        for source in sorted(folder.glob("[0-9][0-9][0-9]-*/README.md"))
    }


@dataclass
class Experiment:
    number: str  # "008"
    question: str
    decision_text: str  # as written in the table, e.g. "Promoted → v1.2"
    decision: str  # promoted, partly promoted, dropped, parked or recorded


EXPERIMENT_ROW = re.compile(r"^\| \[(\d{3})\]\([^)]*\) \| (.+?) \| .+ \| (.+?) \|\s*$", re.M)
DECISIONS = ("partly promoted", "promoted", "dropped", "parked", "recorded")


def read_experiments(page: Path) -> list[Experiment]:
    """The experiments and their decisions, from the table on the experiments page. That
    hand-written table is the published record, so the figure on the page follows it."""
    experiments = []
    for number, question, text in EXPERIMENT_ROW.findall(page.read_text(encoding="utf-8")):
        lowered = text.lower()
        decision = next(d for d in DECISIONS if lowered.startswith(d))
        experiments.append(Experiment(number, question.replace("$", ""), text, decision))
    return experiments


def render_experiment_tiles(experiments: list[Experiment]) -> str:
    """One linked tile per experiment with its decision in words (colour only supports it)."""
    pages = {Path(target).stem[:3]: Path(target).stem for target in experiment_targets().values()}
    tiles_html = "".join(
        f'<a class="sc-exp {e.decision.replace(" ", "-")}" '
        f'href="experiments/{pages[e.number]}.html" '
        f'title="{escape(e.question)} Decision: {escape(e.decision_text)}">'
        f"<b>{e.number}</b><span>{e.decision}</span></a>"
        for e in experiments
        if e.number in pages
    )
    return raw(f'<div class="sc-exps">{tiles_html}</div>') + "\n"


META_LINE = re.compile(r"^- \*\*([^*:]+):\*\*\s*(.*)$")


def experiment_meta(body: str) -> str:
    """The list that opens a write-up (sport, status, code) as a compact block under the
    title, the status first."""
    lines = body.splitlines()
    items: list[list[str]] = []
    end = 0
    for end, text_line in enumerate(lines):  # noqa: B007  (the index is used after the loop)
        found = META_LINE.match(text_line)
        if found:
            items.append([found.group(1), found.group(2)])
        elif items and text_line.startswith("  ") and text_line.strip():
            items[-1][1] += " " + text_line.strip()
        elif items or text_line.strip():
            break
    if not items:
        return body
    items.sort(key=lambda item: item[0] != "Status")
    block = "\n\n".join(f"[{key}]{{.k}} {value}" for key, value in items)
    return f"::: {{.sc-meta}}\n{block}\n:::\n\n" + "\n".join(lines[end:]).lstrip("\n")


def experiment_page(source: Path, target: str) -> str:
    """A write-up as a page: its first heading becomes the page title. The page is not listed
    in the sidebar (the experiments table links to it), so it names the sidebar to show."""
    title = source.read_text(encoding="utf-8").splitlines()[0].removeprefix("# ").strip()
    body = experiment_meta(copied_doc(source, target))
    back = "[← All experiments](../experiments.qmd){.sc-back}"  # above and below the text
    escaped = title.replace('"', '\\"')
    header = f'---\ntitle: "{escaped}"\nsidebar: {SITE_FOLDER.name}\n---\n'
    return f"{header}\n{back}\n\n{body}\n{back}\n"


def write_experiment_pages(site_folder: Path) -> int:
    """Write one page per experiment; old pages are removed first. Returns the count."""
    out = site_folder / EXPERIMENT_PAGES
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    targets = experiment_targets()
    for source, target in targets.items():
        (site_folder / target).write_text(experiment_page(source, target), encoding="utf-8")
    return len(targets)
