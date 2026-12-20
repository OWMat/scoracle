"""The darts data on the website: fragments that the Quarto pages include.

`generate(reports, site_folder)` reads the event's report files (forecast, bracket, Elo
ranking, prediction log, validation) and writes Markdown fragments into
<site_folder>/_generated/ (not in git). The hand-written pages in website/darts-2026/ pull
them in with `{{< include _generated/<name>.md >}}`. HTML is wrapped in raw-HTML blocks, so
Pandoc passes it through untouched; headings stay Markdown, so they appear in the page
outline.

The fragments are built per page group:

- site_forecast.py: forecast, bracket, Elo ratings and the home page card;
- site_evaluation.py: the evaluation page;
- site_how_it_went.py: the "How it went" page;
- site_method.py: validation tables, model card and experiment pages;
- site_figures.py: the SVG figures; site_html.py: what they all share.
"""

import csv
import json
import shutil
from pathlib import Path

import site_how_it_went
import yaml
from event import REPORTS, RULES_FILE, SITE_FOLDER, STATE_FILE
from site_evaluation import load_predictions, render_results
from site_figures import FIGURES, rank_scatter
from site_forecast import (
    render_bracket,
    render_chances,
    render_home,
    render_ranking,
    render_summary,
    render_team,
)
from site_html import raw
from site_method import (
    COPIED_DOCS,
    EXPERIMENTS_ON_SITE,
    copied_doc,
    read_experiments,
    render_experiment_tiles,
    render_rules,
    render_validation_tables,
    write_experiment_pages,
)


def load_team_log(reports: Path) -> list[dict]:
    """The forecast of my final total from every run after the team was locked."""
    path = reports / "wc-team-forecast-log.csv"
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def load_standings(reports: Path) -> dict[str, dict]:
    """Scorito's own numbers after each round (`scorito` in the tournament state file):
    round -> {points_total, place, teams}.

    The event's own reports use the event's state file. Any other reports folder (a test or
    a rehearsal) uses the state file beside it, or none: a rehearsal of last year's
    tournament must not show this year's standings."""
    if reports.resolve() == REPORTS.resolve():
        path = STATE_FILE
    else:
        path = reports.parent / "tournament" / "state.yaml"
        if not path.exists():
            return {}
    state = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return state.get("scorito") or {}


def generate(reports: Path = REPORTS, site_folder: Path = SITE_FOLDER) -> int:
    """Write every fragment into <site_folder>/_generated/. Returns the number of files."""
    out = site_folder / "_generated"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    data = json.loads((reports / "wc-bracket.json").read_text(encoding="utf-8"))
    # The forecast as it stood before the first match; until then it is simply the latest.
    before_file = reports / "wc-bracket-before.json"
    before = json.loads(before_file.read_text(encoding="utf-8")) if before_file.exists() else data
    ranking = reports if (reports / "darts-elo-ranking.csv").exists() else REPORTS
    validation_file = reports / "darts-validation.json"
    if not validation_file.exists():
        validation_file = REPORTS / "darts-validation.json"
    validation = json.loads(validation_file.read_text(encoding="utf-8"))
    experiments = read_experiments(SITE_FOLDER / EXPERIMENTS_ON_SITE[1])
    files = {
        "summary.md": render_summary(before, before),  # pre-tournament: nothing here moves
        "home.md": render_home(data, before, validation, experiments),
        "experiment-tiles.md": render_experiment_tiles(experiments),
        # The ratings page shows the ratings the team was chosen on, so it reads the forecast
        # before the first match; during the tournament only the results pages move.
        "figure-rank-scatter.md": raw(rank_scatter(before, ranking / "darts-elo-ranking.csv"))
        + "\n",
        "heatmap.md": render_chances(before),
        "bracket.md": render_bracket(data, load_predictions(reports)),
        "results.md": render_results(data, load_predictions(reports)),
        "ranking.md": render_ranking(ranking, before),
        "team.md": render_team(before),  # the team as chosen; what it earned: How it went
        "rules.md": render_rules(RULES_FILE),
    }
    files |= {
        Path(target).stem + ".md": copied_doc(source, target)
        for source, target in COPIED_DOCS.items()
    }
    files |= render_validation_tables(validation)
    files |= site_how_it_went.fragments(
        data, before, load_predictions(reports), load_standings(reports), load_team_log(reports)
    )
    files |= {f"figure-{name}.md": raw(draw(validation)) + "\n" for name, draw in FIGURES.items()}
    for name, content in files.items():
        (out / name).write_text(content, encoding="utf-8")
    return len(files) + write_experiment_pages(site_folder)
