"""Tests for the helpers used during the tournament: names, result entry, odds fetching."""

import io
import sys
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

import pytest

from scoracle.games.darts_pipeline import PlayerDirectory, name_key
from scoracle.sources import oddspapi
from scoracle.sources.oddspapi import (
    OddsFormatError,
    parse_fixtures,
    parse_match_odds,
    readable_name,
)
from scoracle.sports.darts.state import (
    PlayedMatch,
    append_results,
    load_results,
    load_state,
    results_file,
)

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS / "darts"))  # darts_result.py, the site_*.py modules
import darts_result  # noqa: E402  (a script, imported to test its parsing)


class Directory(PlayerDirectory):
    """A player directory without a database."""

    def __init__(self, names: dict[str, str]) -> None:
        self.names = dict(names)
        self._ids = {name_key(name): player_id for player_id, name in names.items()}
        self.unknown = set()


DIRECTORY = {"p1": "Luke Littler", "p2": "Karel Sedláček", "p3": "Gian van Veen", "p4": "Ian White"}


def test_names_match_without_accents_capitals_or_punctuation() -> None:
    assert name_key("Karel Sedláček") == name_key("  karel SEDLACEK ") == "karel sedlacek"
    assert name_key("William O'Connor") == "william oconnor"
    # Letters NFKD does not split into a base letter and an accent.
    assert name_key("Sebastian Białecki") == name_key("Sebastian Bialecki")
    assert name_key("Søren Æbelø") == "soren aebelo"
    directory = Directory(DIRECTORY)
    assert directory.id_of("karel sedlacek") == "p2"
    assert directory.unknown == set()


def test_unknown_player_gets_one_stable_id() -> None:
    directory = Directory(DIRECTORY)
    assert directory.id_of("New Qualifier") == directory.id_of("new qualifier")
    assert directory.name_of(directory.id_of("New Qualifier")) == "New Qualifier"
    assert directory.unknown == {"New Qualifier", "new qualifier"}


def test_an_alias_gets_the_database_player_and_keeps_its_own_spelling() -> None:
    import duckdb

    con = duckdb.connect()
    con.execute(
        "CREATE TABLE darts_results AS SELECT 'p9' winner_id, 'Dave Cameron' winner_name,"
        " 'p1' loser_id, 'Luke Littler' loser_name"
    )
    con.execute("CREATE TABLE darts_rankings (player_id VARCHAR, player_name VARCHAR)")
    directory = PlayerDirectory(con, {"David Cameron": "Dave Cameron"})
    assert directory.id_of("David Cameron") == directory.id_of("Dave Cameron") == "p9"
    assert directory.name_of("p9") == "David Cameron"
    assert directory.unknown == set()
    with pytest.raises(ValueError, match="no player"):
        PlayerDirectory(con, {"Someone": "Not In The Data"})


def test_a_surname_is_enough_to_find_a_player() -> None:
    directory = Directory(DIRECTORY)
    assert directory.matching("littler", ["p1", "p2"]) == ["p1"]
    assert directory.matching("van veen", ["p1", "p3"]) == ["p3"]
    assert directory.matching("white", ["p1", "p2"]) == []


def test_result_entry_puts_the_winner_first() -> None:
    assert darts_result.parse_entry("Littler 3-1 White") == ("Littler", "White", "3-1")
    assert darts_result.parse_entry("White 1 - 3 Littler") == ("Littler", "White", "3-1")
    assert darts_result.parse_entry("van Veen wo White") == ("van Veen", "White", None)
    for wrong in ("Littler 2-2 White", "Littler beat White"):
        with pytest.raises(darts_result.EntryError):
            darts_result.parse_entry(wrong)


def test_result_is_matched_to_the_one_open_match() -> None:
    directory = Directory(DIRECTORY)
    fixtures = [(0, "p1", "p4"), (0, "p2", "p3")]
    assert darts_result.find_match("white", "littler", fixtures, directory) == (0, "p4", "p1")
    with pytest.raises(darts_result.EntryError, match="no open match"):
        darts_result.find_match("littler", "van veen", fixtures, directory)


def test_results_file_round_trip_and_merge_with_state(tmp_path: Path) -> None:
    state_path = tmp_path / "state.yaml"
    state_path.write_text(
        "tournament_start: 2026-12-11\n"
        "results:\n  - {round: R1, winner: A, loser: B, score: 3-0}\n",
        encoding="utf-8",
    )
    entered = [
        PlayedMatch(round="R1", winner="C", loser="D", score="3-2", played_on=date(2026, 12, 12)),
        PlayedMatch(round="R1", winner="E", loser="F", walkover=True),
    ]
    append_results(results_file(state_path), entered[:1])
    append_results(results_file(state_path), entered[1:])
    assert load_results(results_file(state_path)) == entered
    assert [m.winner for m in load_state(state_path).results] == ["A", "C", "E"]


# --- OddsPapi -------------------------------------------------------------------------------


def test_readable_name_turns_surname_first_around() -> None:
    assert readable_name("Humphries, Luke") == "Luke Humphries"
    assert readable_name("van Veen, Gian") == "Gian van Veen"
    assert readable_name("Luke Littler") == "Luke Littler"


def test_parse_fixtures_from_the_verified_format() -> None:
    raw = [
        {
            "fixtureId": "id1",
            "participant1Name": "Morris, Tommy",
            "participant2Name": "Humphries, Luke",
            "startTime": "2026-11-05T18:22:00.000Z",
            "statusId": 2,
        },
        {"fixtureId": "id2", "participant1Name": None, "participant2Name": None},
    ]
    (fixture,) = parse_fixtures(raw)
    assert (fixture.player_1, fixture.player_2, fixture.finished) == (
        "Tommy Morris",
        "Luke Humphries",
        True,
    )


def odds_item(markets: dict) -> dict:
    return {"fixtureId": "id1", "bookmakerOdds": {"pinnacle": {"markets": markets}}}


def test_parse_match_odds_from_the_documented_format() -> None:
    winner_market = {
        "outcomes": {
            "192": {"players": {"0": {"price": 4.5}}},
            "191": {"players": {"0": {"price": 1.2}}},
        }
    }
    raw = [odds_item({"191": winner_market}), odds_item({"999": {}})]
    (odds,) = parse_match_odds(raw, "pinnacle")
    assert (odds.fixture_id, odds.odds_1, odds.odds_2) == ("id1", 1.2, 4.5)


@pytest.mark.parametrize(
    "raw",
    [
        {"error": "something"},
        [{"fixtureId": "id1"}],
        [odds_item({"191": {"outcomes": {"191": {"price": 1.2}}}})],
        [odds_item({"191": {"outcomes": {"191": {"players": {"0": {"price": 1.2}}}}}})],
    ],
)
def test_unexpected_odds_format_is_reported_not_guessed(raw: object) -> None:
    with pytest.raises(OddsFormatError):
        parse_match_odds(raw, "pinnacle")


def test_odds_use_home_and_away_labels_and_skip_suspended_prices() -> None:
    def side(label: str, price: float, active: bool = True) -> dict:
        return {"players": {"0": {"bookmakerOutcomeId": label, "price": price, "active": active}}}

    swapped = {"outcomes": {"191": side("away", 4.5), "192": side("home", 1.2)}}
    (odds,) = parse_match_odds([odds_item({"191": swapped})], "pinnacle")
    assert (odds.odds_1, odds.odds_2) == (1.2, 4.5)
    suspended = {"outcomes": {"191": side("home", 1.2, active=False), "192": side("away", 4.5)}}
    assert parse_match_odds([odds_item({"191": suspended})], "pinnacle") == []


def test_a_match_with_one_price_is_skipped_and_the_others_kept() -> None:
    def market(*prices: float) -> dict:
        sides = {str(191 + i): {"players": {"0": {"price": p}}} for i, p in enumerate(prices)}
        return {"191": {"outcomes": sides}}

    raw = [odds_item(market(1.2)), odds_item(market(1.5, 2.5))]
    odds = parse_match_odds(raw, "pinnacle")
    assert [(o.odds_1, o.odds_2) for o in odds] == [(1.5, 2.5)]


def test_a_rate_limited_request_waits_and_tries_again(monkeypatch: pytest.MonkeyPatch) -> None:
    class Response(io.BytesIO):
        def __enter__(self) -> "Response":
            return self

        def __exit__(self, *exc: object) -> None:
            self.close()

    answers = [429, 429, 200]
    waits: list[float] = []

    def fake_urlopen(request: urllib.request.Request, timeout: float) -> Response:
        if answers.pop(0) == 429:
            raise urllib.error.HTTPError("url", 429, "Too Many Requests", None, None)
        return Response(b'[{"fixtureId": "id1"}]')

    monkeypatch.setattr(oddspapi.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(oddspapi.time, "sleep", waits.append)
    client = oddspapi.OddsPapiClient(api_key="not-a-real-key")
    assert client.odds(597, "pinnacle") == [{"fixtureId": "id1"}]
    assert waits == list(oddspapi.RATE_LIMIT_WAITS[:2])
    assert client.calls_made == 3


def test_a_request_that_stays_rate_limited_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    def always_limited(request: urllib.request.Request, timeout: float) -> None:
        raise urllib.error.HTTPError("url", 429, "Too Many Requests", None, None)

    monkeypatch.setattr(oddspapi.urllib.request, "urlopen", always_limited)
    monkeypatch.setattr(oddspapi.time, "sleep", lambda seconds: None)
    with pytest.raises(urllib.error.HTTPError):
        oddspapi.OddsPapiClient(api_key="not-a-real-key").fixtures(597)


def test_a_bookmaker_without_prices_gives_no_odds(monkeypatch: pytest.MonkeyPatch) -> None:
    def not_found(request: urllib.request.Request, timeout: float) -> None:
        body = io.BytesIO(b'{"error": "no odds"}')
        raise urllib.error.HTTPError("url", 404, "Not Found", None, body)  # type: ignore[arg-type]

    monkeypatch.setattr(oddspapi.urllib.request, "urlopen", not_found)
    client = oddspapi.OddsPapiClient(api_key="not-a-real-key")
    assert client.odds(616, "pinnacle") == []
    with pytest.raises(urllib.error.HTTPError):
        client.fixtures(616)


# --- Wikipedia ------------------------------------------------------------------------------

WIKITEXT = """
====Section 1====
{{#invoke:bracket|16TeamBracket
| RD1=First round
| RD1-seed01 = 1
| RD1-team01 = {{#invoke:DartsRankings|PDCFlag|Luke Littler|avg=101.54}}
| RD1-score01 = 3
| RD1-team02 = {{#invoke:DartsRankings|PDCFlag|Ian White|avg=88.10}}
| RD1-score02 = 1
| RD1-team03 = '''[[Gian van Veen (darts player)|Gian van Veen]]'''
| RD1-score03= {{nowrap|'''[[Walkover|w/o]]'''}}
| RD1-team04 = {{flagicon|ENG}} Dom Taylor
| RD1-score04= {{Efn|removed}}
| RD2-team01 = {{#invoke:DartsRankings|PDCFlag|Luke Littler|avg=}}
| RD2-score01 =
| RD2-team02 = {{#invoke:DartsRankings|PDCFlag|Gian van Veen|avg=}}
| RD2-score02 =
}}
===Finals===
{{#invoke:bracket|8TeamBracket
| RD1-team1 = {{#invoke:DartsRankings|PDCFlag|Luke Littler|avg=100.04}}
| RD1-score1 = 5
| RD1-team2 = {{#invoke:DartsRankings|PDCFlag|Ian White|avg=96.75}}
| RD1-score2 = 0
}}
"""


def test_player_name_reads_the_named_txt_parameter() -> None:
    from scoracle.sources.wikipedia import player_name

    assert player_name("{{PDCFlag|txt=Dawid Herberg|flag=POL|avg=}}") == "Dawid Herberg"
    assert player_name("{{#invoke:DartsRankings|PDCFlag|Luke Littler|avg=1}}") == "Luke Littler"


def test_wikipedia_finals_bracket_may_be_a_plain_template() -> None:
    from scoracle.sources.wikipedia import parse_brackets

    plain = WIKITEXT.replace("{{#invoke:bracket|8TeamBracket", "{{8TeamBracket")
    assert plain != WIKITEXT
    assert parse_brackets(plain) == parse_brackets(WIKITEXT)


def test_wikipedia_bracket_gives_draw_results_and_walkovers() -> None:
    from scoracle.sources.wikipedia import PageFormatError, parse_brackets

    draw, matches = parse_brackets(WIKITEXT)
    assert draw == ["Luke Littler", "Ian White", "Gian van Veen", "Dom Taylor"]
    played, walkover, open_match, quarter_final = matches
    assert (played.round, played.winner, played.loser, played.sets_1, played.sets_2) == (
        "R1",
        "Luke Littler",
        "Ian White",
        3,
        1,
    )
    assert (walkover.winner, walkover.loser, walkover.played) == (
        "Gian van Veen",
        "Dom Taylor",
        False,
    )
    assert (open_match.round, open_match.winner) == ("R2", None)
    assert (quarter_final.round, quarter_final.winner) == ("QF", "Luke Littler")
    with pytest.raises(PageFormatError):
        parse_brackets("no brackets here")


# --- website preview --------------------------------------------------------------------------


def bracket_data() -> dict:
    chances = {"A": 0.9, "B": 0.1, "C": 0.6, "D": 0.4}
    return {
        "generated_at": "2026-12-11T12:00+01:00",
        "model_version": "test",
        "placeholder_draw": False,
        "placeholder_categories": False,
        "points_table": "scorito",
        "team_locked": True,
        "rounds": [{"name": "SF", "sets_to_win": 6}, {"name": "F", "sets_to_win": 7}],
        "points": {"SF": {"A": 10, "F": 100}, "F": {"A": 20, "F": 200}},
        "captain_multiplier": {"SF": 4, "F": 4},
        "captains": {"SF": "D"},
        "players": [
            {
                "name": n,
                "category": "F" if n == "D" else "A",
                "world_rank": i,
                "elo": 1800,
                "in_team": n in "AD",
                "chances": {"SF": p, "F": p / 2},
            }
            for i, (n, p) in enumerate(chances.items(), 1)
        ],
        "results": [
            {"round": "SF", "winner": "D", "loser": "C", "score": "6-4", "walkover": False}
        ],
    }


def test_bracket_fills_open_slots_with_the_most_likely_player() -> None:
    import site_forecast

    semi_finals, final = site_forecast.build_rounds(bracket_data())
    assert [m.winner for m in semi_finals] == [None, "D"]
    (match,) = final
    assert match.slots[0].name is None and match.slots[0].likely == ("A", 0.9)
    assert match.slots[1].name == "D"


def test_bracket_page_shows_scores_picks_and_captain_points() -> None:
    import site_forecast
    import site_html

    html = site_forecast.render_bracket(bracket_data())
    assert "★ D" in html and ">6<" in html and ">4<" in html
    assert "A?" in html  # the likely finalist
    # D won the semi-final as captain: 100 x 4, in the team table (forecast page).
    assert "<b>400</b>" in site_forecast.render_team(bracket_data())
    assert site_html.heat_level(0.005) == 0 and site_html.heat_level(0.95) == 7


def test_site_links_follow_copied_documents_and_drop_private_ones(tmp_path: Path) -> None:
    import site_method

    source = tmp_path / "events" / "docs" / "model.md"
    explainer = tmp_path / "events" / "docs" / "explainer.md"
    copied = {source.resolve(): "darts/model/card.md", explainer.resolve(): "darts/model/elo.md"}
    text = (
        "See [the explainer](explainer.md#3-the-idea), [experiment 7](../experiments/007.md), "
        "[the web](https://example.org) and [below](#limits)."
    )
    assert site_method.localise_links(text, source, "darts/model/card.md", copied) == (
        "See [the explainer](elo.md#3-the-idea), experiment 7, "
        "[the web](https://example.org) and [below](#limits)."
    )


def test_site_links_to_experiments_go_to_the_experiments_page(tmp_path: Path) -> None:
    import site_method

    source = tmp_path / "event" / "docs" / "model.md"
    experiments = (tmp_path / "event" / "experiments", "method/experiments.qmd")
    text = (
        "Tested in [007](../experiments/007-pools/README.md#result), see [code](../../src/elo.py)."
    )
    # The experiment file does not exist: matching is by folder, as in the public copy.
    assert site_method.localise_links(text, source, "method/card.qmd", {}, experiments) == (
        "Tested in [007](experiments.qmd), see code."
    )


def test_every_numbered_experiment_gets_a_page_and_nothing_else(tmp_path: Path) -> None:
    import site_method

    for name in ("001-pools/README.md", "014-moving/README.md", "014-moving/run.py", "README.md"):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text(f"# {name}\n", encoding="utf-8")
    targets = site_method.experiment_targets(tmp_path)
    assert list(targets.values()) == [
        "method/experiments/001-pools.qmd",
        "method/experiments/014-moving.qmd",
    ]


def test_link_check_skips_pages_written_at_build_time() -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
    import check_links

    root = check_links.ROOT
    page = root / "website" / "darts-2026" / "method" / "experiments" / "008-x.qmd"
    assert check_links.is_generated(page)
    assert not check_links.is_generated(root / "website" / "darts-2026" / "method" / "x.qmd")


def test_ranking_difference_is_world_rank_minus_elo_rank() -> None:
    import site_forecast

    assert site_forecast.rank_difference({"rank": "4", "world_rank": "6"}) == "+2"
    assert site_forecast.rank_difference({"rank": "9", "world_rank": "3"}) == "−6"
    assert site_forecast.rank_difference({"rank": "9", "world_rank": ""}) == "–"
    cell = site_forecast.difference_cell({"rank": "4", "world_rank": "6"})
    assert 'class="up">▲</span> 2' in cell


def test_summary_counts_points_and_picks_still_in() -> None:
    import site_forecast

    summary = site_forecast.render_summary(bracket_data())
    assert "<b>400</b>" in summary  # D won the semi-final as captain
    assert "<b>1 of 3</b>" in summary and "<b>2 of 2</b>" in summary


def test_results_page_scores_the_forecast_and_the_team(tmp_path: Path) -> None:
    import site_evaluation

    (tmp_path / "wc-prediction-log.csv").write_text(
        "logged_at,model,round,player_a,player_b,p_a,from_odds,market_weight\n"
        "2026-12-10T10:00,test,SF,C,D,0.5,0,0.7\n"
        "2026-12-11T10:00,test,SF,C,D,0.6,0,0.7\n",  # the later forecast counts
        encoding="utf-8",
    )
    predictions = site_evaluation.load_predictions(tmp_path)
    (score,) = site_evaluation.round_scores(bracket_data(), predictions)
    assert (score.played, score.forecast, score.favourite_won) == (1, 1, 0)  # D had 40%
    assert score.winner_chance == pytest.approx(0.4)
    assert (score.captain, score.captain_won, score.points) == ("D", True, 400)
    page = site_evaluation.render_results(bracket_data(), predictions)
    assert "D (won)" in page and "0.916" in page  # -ln(0.4)
    assert "The tournament has not started" in site_evaluation.render_results(
        bracket_data() | {"results": []}, {}
    )


def test_section_card_shows_the_favourite_of_each_half_until_its_last_match_is_known() -> None:
    import site_forecast

    def player(name: str, chance: float, in_team: bool = False) -> dict:
        return {"name": name, "in_team": in_team, "chances": {"R4": chance}}

    # A and B share the top half, so the second favourite B cannot reach the last match
    # against A; the box shows A against C, the favourite of the bottom half, in draw order.
    section = [player("A", 0.4, True), player("B", 0.3), player("C", 0.2), player("D", 0.1)]
    unknown = site_forecast.Match("R4", (site_forecast.Slot(None), site_forecast.Slot(None)))
    card = site_forecast.section_card(3, section, unknown, {}, {})
    assert ">B<" not in card and card.index(">A<") < card.index(">C<")
    assert 'href="#section-3"' in card and "1 of my picks" in card and "40%" in card


def test_site_figures_are_inline_svg_with_separated_labels() -> None:
    import json
    import re

    import site_figures

    report_file = SCRIPTS.parent / "events" / "darts-2026" / "reports" / "darts-validation.json"
    report = json.loads(report_file.read_text(encoding="utf-8"))
    for name, draw in site_figures.FIGURES.items():
        html = draw(report)
        assert html.startswith('<figure class="sc-figure') and '<svg class="sc-fig"' in html
        assert name == "pipeline" or "<figcaption>" in html  # the diagram needs no caption
    # The curve labels of the match-probability figure must not overlap (13 px apart).
    curves = site_figures.match_probability(report)
    label_ys = sorted(
        float(y)
        for y in re.findall(
            r'<text x="[\d.]+" y="([\d.]+)" text-anchor="start" class="label"', curves
        )
    )
    assert len(label_ys) == 6
    assert all(b - a >= 13 for a, b in zip(label_ys, label_ys[1:], strict=False))


def test_validation_tables_come_from_the_report() -> None:
    import site_method

    report = {
        "matches": {"all": 10, "main": 4},
        "models": {
            name: {
                "main": {"log_loss": 0.6, "favourite_won": 0.65},
                "all": {"log_loss": 0.61, "favourite_won": 0.64},
            }
            for name in ("plain", "v1.3.1")
        },
        "bootstrap": {
            "comparisons": [
                {
                    "new": "v1.3.1",
                    "old": "plain",
                    "gain": 0.0223,
                    "low": -0.0011,
                    "high": 0.037,
                    "share_better": 1.0,
                }
            ]
        },
        "calibration": [{"band": "50%–55%", "matches": 1437, "predicted": 0.5255, "won": 0.5324}],
    }
    tables = site_method.render_validation_tables(report)
    assert "| **0.6000** |" in tables["validation-versions.md"]  # the frozen model in bold
    assert "| 0.022 | −0.001 to 0.037 | 100% of resamples |" in tables["validation-bootstrap.md"]
    assert "| 50%–55% | 1,437 | 52.5% | 53.2% |" in tables["validation-calibration.md"]


def test_forecast_note_shows_the_stage_not_a_date() -> None:
    import site_html

    data = bracket_data()  # 4 players: semi-finals and final; one semi-final played
    assert site_html.stage(data) == "forecast during semi-finals"
    assert site_html.stage(data | {"results": []}) == "forecast before the first match"
    note = site_html.preview_note(data | {"generated_at": "2026-12-20T21:15+01:00"})
    assert "2026-12-20" not in note and "21:15" not in note
