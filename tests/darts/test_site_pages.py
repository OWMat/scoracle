"""The generated website fragments: the parts that turn report data into page elements.

The fragments are HTML, so the tests check what a page must show (a player, a number, a
state), not the markup around it.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "darts"))
import site_evaluation  # noqa: E402
import site_figures  # noqa: E402  (scripts, imported to test them)
import site_forecast  # noqa: E402
import site_html  # noqa: E402
import site_method  # noqa: E402


def player(name: str, category: str, world_rank: int, in_team: bool, semi: float, final: float):
    return {
        "name": name,
        "category": category,
        "world_rank": world_rank,
        "elo": 2000 - 10 * world_rank,
        "in_team": in_team,
        "chances": {"SF": semi, "F": final},
    }


@pytest.fixture
def data() -> dict:
    """A four-player tournament: two semi-finals and a final, nothing played yet."""
    return {
        "model_version": "test-model",
        "placeholder_draw": True,
        "points_table": "rising",
        "team_locked": False,
        "rounds": [{"name": "SF"}, {"name": "F"}],
        "points": {"SF": {"A": 10, "B": 20}, "F": {"A": 30, "B": 60}},
        "captain_multiplier": {"SF": 3, "F": 4},
        "captains": {},
        "players": [
            player("Ann Able", "A", 1, True, 0.8, 0.5),
            player("Bob Baker", "B", 4, False, 0.2, 0.05),
            player("Cy Cole", "A", 2, False, 0.6, 0.3),
            player("Di Dunn", "B", 3, True, 0.4, 0.15),
        ],
        "results": [],
    }


def with_semi_final(data: dict) -> dict:
    result = {"round": "SF", "winner": "Ann Able", "loser": "Bob Baker", "score": "6-2"}
    return data | {"results": [result | {"walkover": False}]}


def test_expected_points_sums_chance_times_points_over_the_rounds(data: dict) -> None:
    ann = data["players"][0]
    assert site_forecast.expected_points(ann, data) == pytest.approx(0.8 * 10 + 0.5 * 30)


def test_team_panel_lists_only_the_picks_with_their_total(data: dict) -> None:
    panel = site_forecast.team_panel(data)
    assert "Ann Able" in panel and "Di Dunn" in panel
    assert "Bob Baker" not in panel
    # Ann 23 + Di (0.4 * 20 + 0.15 * 60 = 17) = 40 expected points.
    assert "Team total: 40 expected points" in panel
    assert "placeholder" in panel


def test_team_table_appears_only_once_there_are_results(data: dict) -> None:
    assert "<table" not in site_forecast.render_team(data)
    assert "<table" in site_forecast.render_team(with_semi_final(data))


def test_scorecard_has_a_tile_for_every_round_before_the_tournament(data: dict) -> None:
    card = site_evaluation.scorecard(data, [])
    assert card.count("not played yet") == 2
    assert "2 matches" in card and "1 match<" in card


def test_scorecard_fills_in_a_round_that_has_results(data: dict) -> None:
    played = with_semi_final(data)
    forecast = {("SF", frozenset(("Ann Able", "Bob Baker"))): {"Ann Able": 0.8, "Bob Baker": 0.2}}
    card = site_evaluation.scorecard(played, site_evaluation.round_scores(played, forecast))
    assert "1 of 2 played" in card
    assert "favourite won 1 of 1" in card
    assert "10 points" in card  # Ann is a pick in category A, no captain set
    assert card.count("not played yet") == 1


def test_status_note_labels_a_placeholder_draw(data: dict) -> None:
    assert "Placeholder draw" in site_html.preview_note(data)
    assert "Placeholder draw" not in site_html.preview_note(data | {"placeholder_draw": False})


def test_heatmap_rows_carry_the_numbers_for_the_comparison_chart(data: dict) -> None:
    heatmap = site_forecast.render_chances(data)
    assert 'data-label="Ann Able" data-chances="80.0,50.0"' in heatmap
    assert 'data-selected="Ann Able|Cy Cole"' in heatmap  # the two title favourites


def test_experiments_are_read_from_the_table_on_the_page(tmp_path: Path) -> None:
    page = tmp_path / "experiments.qmd"
    page.write_text(
        "| # | Question | Result | Decision |\n|---|---|---|---|\n"
        "| [001](experiments/001-a.qmd) | First? | better | Promoted → v1.1 |\n"
        "| [002](experiments/002-b.qmd) | Second? | mixed | Partly promoted |\n"
        "| [003](experiments/003-c.qmd) | Third? | worse | Dropped; fixes promoted |\n"
        "| [004](experiments/004-d.qmd) | Fourth? | unclear | Parked for the next version |\n"
        "| [005](experiments/005-e.qmd) | Fifth? | fine | Recorded |\n",
        encoding="utf-8",
    )
    experiments = site_method.read_experiments(page)
    assert [e.number for e in experiments] == ["001", "002", "003", "004", "005"]
    assert [e.decision for e in experiments] == [
        "promoted",
        "partly promoted",
        "dropped",
        "parked",
        "recorded",
    ]


def test_experiment_meta_puts_the_status_first_and_keeps_the_text() -> None:
    body = (
        "- **Sport / game:** darts\n- **Status:** dropped (one idea); promoted (a\n"
        "  data fix)\n- **Code:** run.py\n\n## Question\n\nDoes it help?\n"
    )
    page = site_method.experiment_meta(body)
    assert page.index("[Status]") < page.index("[Sport / game]")
    assert "promoted (a data fix)" in page  # the wrapped line is joined
    assert page.rstrip().endswith("Does it help?")


def test_experiment_meta_leaves_a_page_without_the_list_alone() -> None:
    assert site_method.experiment_meta("## Question\n\nText.\n") == "## Question\n\nText.\n"


VALIDATION = {
    "matches": {"main": 100, "all": 1000},
    "models": {
        "plain": {"main": {"log_loss": 0.64}, "all": {"log_loss": 0.63}},
        "v1": {"main": {"log_loss": 0.62}, "all": {"log_loss": 0.625}},
        "v9": {"main": {"log_loss": 0.61}, "all": {"log_loss": 0.62}},
    },
    "bootstrap": {
        "resamples": 10,
        "comparisons": [{"new": "v9", "old": "plain", "gain": 0.03, "low": 0.01, "high": 0.05}],
    },
}


def test_home_card_shows_the_stage_the_favourite_and_the_evidence(data: dict) -> None:
    experiments = [
        site_method.Experiment("001", "First?", "Promoted", "promoted"),
        site_method.Experiment("002", "Second?", "Dropped", "dropped"),
    ]
    home = site_forecast.render_home(data, data, VALIDATION, experiments)
    assert "Forecast before the first match" in home
    assert "Ann Able has the highest title probability, 50%" in home
    assert "0.610" in home and "0.640" in home  # newest version against the plain Elo
    assert "experiments; 1 changed the forecast" in home


def test_version_steps_draws_a_version_it_has_no_note_for() -> None:
    figure = site_figures.version_steps(VALIDATION)
    assert "0.6100" in figure and ">v9<" in figure


def write_ranking(path: Path, rows: list[tuple[int, str]]) -> Path:
    lines = ["rank,player,elo,world_rank,wins,losses,last_match"]
    lines += [f"{rank},{name},2000,1,10,5,2026-10-01" for rank, name in rows]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_rank_scatter_draws_the_players_with_a_place_in_both_rankings(
    data: dict, tmp_path: Path
) -> None:
    ranking = write_ranking(tmp_path / "ranking.csv", [(1, "Ann Able"), (9, "Di Dunn")])
    figure = site_figures.rank_scatter(data, ranking)
    assert figure.count("<circle") == 2
    assert "Di Dunn: Order of Merit 3, Elo rank 9" in figure


def test_rank_scatter_is_empty_without_players_in_both_rankings(data: dict, tmp_path: Path) -> None:
    ranking = write_ranking(tmp_path / "ranking.csv", [(1, "Someone Else")])
    assert site_figures.rank_scatter(data, ranking) == ""


def test_margin_figure_uses_the_forecast_s_own_conversion() -> None:
    figure = site_figures.margin_removal({})
    assert "favourite 90.0%" in figure and "outsider 10.0%" in figure  # Shin's method
    assert "favourite 88.1%" in figure  # normalisation


def test_home_card_reports_progress_once_matches_are_played(data: dict) -> None:
    home = site_forecast.render_home(with_semi_final(data), data, VALIDATION, [])
    assert "Forecast during semi-finals" in home
    assert "1 of 3 matches played; 2 of my 2 picks are still in, with 10 Scorito points" in home


# --- how it went ------------------------------------------------------------------------------

import site_how_it_went  # noqa: E402

FORECAST = {
    "simulations": 1000,
    "mean_total": 60.0,
    "mean_base": 40.0,
    "captain_bonus": {"SF": 12.0, "F": 8.0},
    "percentiles": [float(v) for v in range(1, 100)],
}


def played(data: dict) -> dict:
    """Ann (a pick, captain) wins her semi-final; Di (a pick) loses hers."""
    results = [
        {"round": "SF", "winner": "Ann Able", "loser": "Bob Baker", "score": "6-2"},
        {"round": "SF", "winner": "Cy Cole", "loser": "Di Dunn", "score": "6-4"},
    ]
    return data | {
        "results": [r | {"walkover": False} for r in results],
        "captains": {"SF": "Ann Able"},
    }


def test_picks_record_wins_losses_and_the_captain_s_extra(data: dict) -> None:
    ann, di = site_how_it_went.picks(played(data), data)
    assert ann.cells["SF"].state == "won" and ann.cells["SF"].base == 10
    assert ann.cells["SF"].bonus == 20  # captain: the points count three times
    assert ann.total == 30 and ann.base == 10
    assert di.cells["SF"].state == "lost" and di.total == 0
    assert ann.cells["F"].state == ""  # not played yet


def test_expected_points_per_round_before_the_tournament(data: dict) -> None:
    expected = site_how_it_went.expected_before(data, data | {"team_forecast": FORECAST})
    # Semi-finals: Ann 0.8 x 10 + Di 0.4 x 20 = 16 from wins, 12 from the captain.
    assert expected["SF"] == (pytest.approx(16.0), 12.0)
    assert site_how_it_went.expected_before(data, data)["SF"][1] is None  # an older report


def test_expected_points_just_before_a_round_use_the_stored_probabilities(data: dict) -> None:
    predictions = {
        ("SF", frozenset(("Ann Able", "Bob Baker"))): {"Ann Able": 0.9, "Bob Baker": 0.1},
        ("SF", frozenset(("Cy Cole", "Di Dunn"))): {"Cy Cole": 0.5, "Di Dunn": 0.5},
    }
    expected = site_how_it_went.expected_at_round(played(data), predictions)
    # Ann as captain: 0.9 x 10 x 3 = 27; Di: 0.5 x 20 = 10.
    assert expected == {"SF": pytest.approx(37.0)}


def test_a_round_with_unknown_matches_has_no_expectation_yet(data: dict) -> None:
    one_match = {("SF", frozenset(("Ann Able", "Bob Baker"))): {"Ann Able": 0.9, "Bob Baker": 0.1}}
    assert site_how_it_went.expected_at_round(data, one_match) == {}


def test_summary_before_the_tournament_shows_the_expectation(data: dict) -> None:
    summary = site_how_it_went.render_summary(data, data | {"team_forecast": FORECAST}, {})
    assert "40 from wins and 20 from the captain" in summary
    assert "10 to 90" in summary  # the 10th and 90th percentile


def test_summary_uses_scorito_s_numbers_once_they_are_entered(data: dict) -> None:
    standings = {"SF": {"points_total": 30, "place": 400, "teams": 10000}}
    summary = site_how_it_went.render_summary(played(data), data, standings)
    assert "top 4.0%" in summary and "place 400 of 10,000 teams" in summary
    assert "1 of 2" in summary  # picks that won a match
    assert "differs" not in summary
    off = {"SF": {"points_total": 45, "place": 400, "teams": 10000}}
    assert "differs" in site_how_it_went.render_summary(played(data), data, off)


def test_rounds_table_fills_a_played_round_and_keeps_the_others_open(data: dict) -> None:
    standings = {"SF": {"place": 400, "teams": 800}}
    table = site_how_it_went.rounds_table(played(data), data, {}, standings)
    assert "Ann Able (won)" in table and "1 of 2" in table
    assert '<td class="strong">30</td>' in table
    assert "<td>400</td><td>50%</td>" in table
    assert table.count("<td>–</td>") >= 4  # the final is not played


def test_a_captain_still_to_play_is_not_counted_or_called_absent(data: dict) -> None:
    # Only the other semi-final is played, and the captain is already published.
    started = with_semi_final(data) | {"captains": {"SF": "Di Dunn"}}
    table = site_how_it_went.rounds_table(started, data, {}, {})
    assert "Di Dunn (to play)" in table and "(1 of 2 played)" in table
    assert "my captain won" not in site_how_it_went.render_summary(started, data, {})


def test_standing_figure_waits_for_a_place_to_be_entered(data: dict) -> None:
    assert "Not yet" in site_how_it_went.standing_figure(data, {})
    figure = site_how_it_went.standing_figure(played(data), {"SF": {"place": 400, "teams": 10000}})
    assert "top 4.0%" in figure and "<circle" in figure


def test_team_grid_marks_wins_losses_and_the_captain(data: dict) -> None:
    grid = site_how_it_went.team_grid(played(data), data)
    assert 'class="c won cap"' in grid and ">30<" in grid
    assert 'class="c lost"' in grid


HISTOGRAM = {"start": 0, "width": 25, "counts": [100, 500, 300, 100]}


def finished(data: dict) -> dict:
    """The semi-finals as in `played`, then Ann (captain in the semi-final only) wins the final."""
    semis = played(data)
    final = {"round": "F", "winner": "Ann Able", "loser": "Cy Cole", "score": "7-3"}
    return semis | {"results": [*semis["results"], final | {"walkover": False}]}


def test_histogram_marks_my_total_only_when_the_tournament_is_over(data: dict) -> None:
    before = data | {"team_forecast": FORECAST | {"histogram": HISTOGRAM}}
    during = site_how_it_went.histogram_figure(played(data), before, {})
    assert during.count('class="bar"') == 4 and "median 50" in during
    assert "my total" not in during  # a total so far is not comparable to final totals
    after = site_how_it_went.histogram_figure(finished(data), before, {})
    assert "my total 60" in after  # 10 + 2 x 10 as captain in the semi-final, + 30 in the final
    assert "Not yet" in site_how_it_went.histogram_figure(
        data, data | {"team_forecast": FORECAST}, {}
    )


def test_every_fragment_is_written_before_and_during_the_tournament(data: dict) -> None:
    for state in (data, played(data)):
        fragments = site_how_it_went.fragments(state, data, {}, {})
        assert len(fragments) == 6 and all(text.strip() for text in fragments.values())


def test_rules_tables_follow_the_rules_file():
    import event  # noqa: PLC0415  (scripts/darts/event.py, on the path set above)

    text = site_method.render_rules(event.RULES_FILE)
    assert "| Round 1 | 10 | 15 | 25 | 35 | 50 | 75 | × 3 |" in text
    assert "| Final | 125 | 180 | 180 | 180 | 180 | 180 | × 4 |" in text
    assert "| Players | 3 | 3 | 3 | 3 | 4 | 4 | 20 |" in text


def test_a_played_match_shows_the_forecast_that_stood_before_it(data: dict) -> None:
    predictions = {
        ("SF", frozenset(("Ann Able", "Bob Baker"))): {"Ann Able": 0.8, "Bob Baker": 0.2}
    }
    bracket = site_forecast.render_bracket(with_semi_final(data), predictions)
    assert 'title="Forecast before the match">80%</span><span>6</span>' in bracket
    assert 'title="Forecast before the match">20%</span><span>2</span>' in bracket
    # Without a logged forecast the score stands alone.
    assert "Forecast before the match" not in site_forecast.render_bracket(with_semi_final(data))


def test_a_section_box_shows_its_last_match_like_the_brackets_below(data: dict) -> None:
    players = {p["name"]: p for p in data["players"]}
    pair = data["players"][:2]

    def card(state: dict, forecast: dict[str, float] | None = None) -> str:
        match = site_forecast.build_rounds(state)[0][0]
        match.forecast = forecast
        return site_forecast.section_card(1, pair, match, state, players)

    played_card = card(with_semi_final(data), {"Ann Able": 0.8, "Bob Baker": 0.2})
    assert "80%</span><span>6</span>" in played_card
    assert "20%</span><span>2</span>" in played_card and "Bob Baker" in played_card
    # Both players known, not played yet: each player's chance of winning the match.
    assert '<span class="num">80%</span>' in card(data)
