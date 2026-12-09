"""Tests for the tournament pipeline: results so far, odds, draws, team simulation."""

import random
from datetime import date
from pathlib import Path

import pytest

from scoracle.games.darts_manager import (
    TeamSimulation,
    expected_points,
    load_points_scenarios,
    score_path,
    simulate_team,
)
from scoracle.games.darts_pipeline import (
    build_tournament,
    categories_by_rank,
    load_assumptions,
    results_for_elo,
)
from scoracle.sports.darts.draw import replace_player, seed_order, seeded_draw
from scoracle.sports.darts.elo import WORLD_CHAMPIONSHIP_ID, EloConfig, EloRatings, Match
from scoracle.sports.darts.forecast import MarketPrice, MatchupModel, Strengths
from scoracle.sports.darts.match import MatchFormat
from scoracle.sports.darts.odds import (
    blend,
    consensus,
    implied_probability,
    normalised_probability,
)
from scoracle.sports.darts.state import PlayedMatch, TournamentState, load_market, load_state
from scoracle.sports.darts.tournament import KnockoutTournament, Result, Round

ROOT = Path(__file__).resolve().parents[2]
TOURNAMENT_DIR = ROOT / "events" / "darts-2026" / "tournament"

ROUNDS = [
    Round("QF", MatchFormat(sets_to_win=5)),
    Round("SF", MatchFormat(sets_to_win=6)),
    Round("F", MatchFormat(sets_to_win=7)),
]
DRAW = [f"P{i}" for i in range(1, 9)]
RATINGS = {player: 0.1 * (8 - i) for i, player in enumerate(DRAW)}  # P1 strongest
BEST_OF_5 = MatchFormat(sets_to_win=3)


def strengths(elo: dict[str, float], outsiders: set[str] = frozenset()) -> Strengths:
    return Strengths(
        elo=elo,
        scale=1000.0,
        outsiders=frozenset(outsiders),
        on=date(2026, 12, 11),
        newcomer_elo=1450.0,
    )


# --- tournament: results so far -------------------------------------------------------------


def test_played_matches_are_fixed() -> None:
    upset = Result("QF", winner="P2", loser="P1")
    for probs in (
        KnockoutTournament(DRAW, RATINGS, ROUNDS, results=[upset]).exact(),
        KnockoutTournament(DRAW, RATINGS, ROUNDS, results=[upset]).simulate(2_000, seed=1),
    ):
        assert probs["P2"]["QF"] == 1.0
        assert probs["P1"] == {"QF": 0.0, "SF": 0.0, "F": 0.0}


def test_exit_of_the_favourite_helps_the_rest_of_the_bracket() -> None:
    before = KnockoutTournament(DRAW, RATINGS, ROUNDS).exact()
    after = KnockoutTournament(DRAW, RATINGS, ROUNDS, results=[Result("QF", "P2", "P1")]).exact()
    assert after["P3"]["SF"] > before["P3"]["SF"]  # P3 now meets P2 instead of P1
    assert after["P8"]["F"] > before["P8"]["F"]


def test_fixtures_lists_matches_with_known_players() -> None:
    tournament = KnockoutTournament(DRAW, RATINGS, ROUNDS)
    assert tournament.fixtures() == [
        (0, "P1", "P2"),
        (0, "P3", "P4"),
        (0, "P5", "P6"),
        (0, "P7", "P8"),
    ]
    results = [Result("QF", "P1", "P2"), Result("QF", "P4", "P3")]
    later = KnockoutTournament(DRAW, RATINGS, ROUNDS, results=results)
    assert later.fixtures() == [(0, "P5", "P6"), (0, "P7", "P8"), (1, "P1", "P4")]


@pytest.mark.parametrize(
    ("results", "message"),
    [
        ([Result("QF", "P1", "P3")], "cannot meet"),
        ([Result("SF", "P1", "P3")], "no win in QF"),
        ([Result("QF", "P1", "Nobody")], "not in the draw"),
        ([Result("R9", "P1", "P2")], "unknown round"),
        ([Result("QF", "P1", "P2"), Result("QF", "P2", "P1")], "two results"),
    ],
)
def test_results_must_fit_the_bracket(results: list[Result], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        KnockoutTournament(DRAW, RATINGS, ROUNDS, results=results)


def test_match_model_replaces_ratings() -> None:
    tournament = KnockoutTournament(
        DRAW, None, ROUNDS, match_model=lambda a, b, r: 1.0 if a < b else 0.0
    )
    assert tournament.exact()["P1"]["F"] == 1.0


def test_play_once_returns_a_whole_tournament() -> None:
    path = KnockoutTournament(DRAW, RATINGS, ROUNDS).play_once(random.Random(3))
    assert [len(played) for played in path] == [4, 2, 1]
    assert {w for w, _ in path[1]} | {lo for _, lo in path[1]} == {w for w, _ in path[0]}


# --- odds -------------------------------------------------------------------------------------


def test_implied_probability_removes_the_margin() -> None:
    assert implied_probability(1.9, 1.9) == pytest.approx(0.5)
    # 0.80 + 0.25 = 1.05: Shin's method takes half of the 0.05 off each player.
    assert implied_probability(1.25, 4.0) == pytest.approx(0.775)
    assert implied_probability(4.0, 1.25) == pytest.approx(0.225)
    assert normalised_probability(1.25, 4.0) == pytest.approx(0.8 / 1.05)
    with pytest.raises(ValueError):
        implied_probability(0.9, 4.0)


def test_shin_probability_is_lower_for_the_outsider_than_normalising() -> None:
    for favourite, outsider in [(1.8, 2.05), (1.22, 4.07), (1.08, 8.0), (1.001, 501.0)]:
        shin = implied_probability(outsider, favourite)
        assert 0 < shin < normalised_probability(outsider, favourite)
        assert shin + implied_probability(favourite, outsider) == pytest.approx(1.0)


def test_blend_weights_model_and_market() -> None:
    assert blend(0.6, 0.8, market_weight=0.0) == pytest.approx(0.6)
    assert blend(0.6, 0.8, market_weight=1.0) == pytest.approx(0.8)
    assert 0.6 < blend(0.6, 0.8, market_weight=0.7) < 0.8
    assert blend(0.5, 0.5, market_weight=0.7) == pytest.approx(0.5)


def test_consensus_ignores_one_odd_bookmaker() -> None:
    assert consensus([0.60, 0.62, 0.95]) == pytest.approx(0.62)


def test_load_market_uses_latest_price_per_bookmaker(tmp_path: Path) -> None:
    odds = tmp_path / "odds.csv"
    odds.write_text(
        "taken_at,round,player_a,player_b,bookmaker,odds_a,odds_b\n"
        "2026-12-01T10:00,R1,Ann,Bob,book1,2.0,2.0\n"
        "2026-12-05T10:00,R1,Ann,Bob,book1,1.5,3.0\n"  # newer price replaces the first
        "2026-12-05T10:00,R1,Bob,Ann,book2,3.0,1.5\n",  # same match, players swapped
        encoding="utf-8",
    )
    assert load_market(odds) == {"R1": [("Ann", "Bob", pytest.approx(2 / 3))]}
    assert load_market(tmp_path / "missing.csv") == {}


# --- forecast model ---------------------------------------------------------------------------


def test_pro_vs_outsider_gap_is_shrunk() -> None:
    plain = MatchupModel(strengths({"pro": 1800.0, "other": 1500.0}))
    recalibrated = MatchupModel(strengths({"pro": 1800.0, "other": 1500.0}, {"other"}))
    assert recalibrated.leg_gap("pro", "other") == pytest.approx(
        0.9 * plain.leg_gap("pro", "other")
    )
    p_plain = plain.match_probability("pro", "other", BEST_OF_5)
    assert 0.5 < recalibrated.match_probability("pro", "other", BEST_OF_5) < p_plain


def test_unknown_player_is_rated_as_outsider() -> None:
    model = MatchupModel(strengths({"pro": 1800.0}))
    assert model.strengths.elo_of("new:Somebody") == 1450.0
    assert model.gap_factor("pro", "new:Somebody") == 0.9


def test_matchup_is_symmetric() -> None:
    model = MatchupModel(strengths({"a": 1700.0, "b": 1600.0}))
    total = model.match_probability("a", "b", BEST_OF_5) + model.match_probability(
        "b", "a", BEST_OF_5
    )
    assert total == pytest.approx(1.0)


def test_market_price_is_used_and_carries_to_later_rounds() -> None:
    model = MatchupModel(strengths({"a": 1600.0, "b": 1600.0, "c": 1600.0}))
    priced = model.with_market([MarketPrice("a", "b", 0.75, BEST_OF_5)], market_weight=1.0)
    assert priced.match_probability("a", "b", BEST_OF_5) == pytest.approx(0.75)
    assert priced.match_probability("b", "a", BEST_OF_5) == pytest.approx(0.25)
    # the market rates a above b, so a is now also favourite against c, and b the underdog
    assert priced.match_probability("a", "c", BEST_OF_5) > 0.5
    assert priced.match_probability("b", "c", BEST_OF_5) < 0.5
    # in a longer format, the adjusted strengths reproduce more than the best-of-5 price
    assert priced.match_probability(
        "a", "c", MatchFormat(sets_to_win=7)
    ) > priced.match_probability("a", "c", BEST_OF_5)


def test_blend_parts_keep_the_model_and_the_market_probability() -> None:
    model = MatchupModel(strengths({"a": 1700.0, "b": 1600.0, "c": 1600.0}))
    p_model = model.match_probability("a", "b", BEST_OF_5)
    priced = model.with_market([MarketPrice("a", "b", 0.9, BEST_OF_5)], market_weight=0.7)
    assert priced.blend_parts("a", "b") == pytest.approx((p_model, 0.9))
    assert priced.blend_parts("b", "a") == pytest.approx((1 - p_model, 0.1))
    assert priced.blend_parts("a", "c") is None  # no price for this match
    # the two parts and the weight give back the forecast
    forecast = priced.match_probability("a", "b", BEST_OF_5)
    assert blend(p_model, 0.9, 0.7) == pytest.approx(forecast)


def test_market_weight_zero_changes_nothing() -> None:
    model = MatchupModel(strengths({"a": 1700.0, "b": 1600.0}))
    before = model.match_probability("a", "b", BEST_OF_5)
    priced = model.with_market([MarketPrice("a", "b", 0.9, BEST_OF_5)], market_weight=0.0)
    assert priced.match_probability("a", "b", BEST_OF_5) == pytest.approx(before)
    assert priced.offsets["a"] == pytest.approx(0.0, abs=1e-6)


# --- draw -------------------------------------------------------------------------------------


def test_seed_order_keeps_top_seeds_apart() -> None:
    assert seed_order(8) == [1, 8, 4, 5, 2, 7, 3, 6]
    order = seed_order(32)
    assert sorted(order) == list(range(1, 33))
    assert order.index(1) < 16 <= order.index(2)  # opposite halves
    with pytest.raises(ValueError):
        seed_order(6)


def test_seeded_draw_places_every_player_once() -> None:
    seeds = [f"S{i}" for i in range(1, 33)]
    others = [f"U{i}" for i in range(96)]
    draw = seeded_draw(seeds, others, random.Random(1))
    assert sorted(draw) == sorted(seeds + others)
    assert draw[0] == "S1" and all(player.startswith("S") for player in draw[0::4])
    assert draw != seeded_draw(seeds, others, random.Random(2))


def test_replace_player_takes_over_the_slot() -> None:
    assert replace_player(["a", "b", "c"], "b", "x") == ["a", "x", "c"]
    with pytest.raises(ValueError, match="not in the draw"):
        replace_player(["a", "b"], "z", "x")
    with pytest.raises(ValueError, match="already in the draw"):
        replace_player(["a", "b"], "a", "b")


# --- state file -------------------------------------------------------------------------------


def test_event_state_and_assumptions_files_load() -> None:
    state = load_state(TOURNAMENT_DIR / "state.yaml")
    assert state.tournament_start == date(2026, 12, 11)
    assumptions = load_assumptions(TOURNAMENT_DIR / "assumptions.yaml")
    assert sum(assumptions.players_per_category.values()) == 20
    assert assumptions.baseline in assumptions.scenarios
    bands = sorted(assumptions.category_by_rank.values())
    assert bands[0][0] == 1 and bands[-1][1] == 128
    assert all(prev[1] + 1 == nxt[0] for prev, nxt in zip(bands, bands[1:], strict=False))


def test_points_scenarios_are_base_times_round_factor() -> None:
    tables = load_points_scenarios(TOURNAMENT_DIR / "assumptions.yaml")
    assert tables["flat"]["R2"] == {"A": 10, "B": 15, "C": 25, "D": 50, "E": 50, "F": 100}
    assert tables["rising"]["F"]["A"] == 40
    assert all(set(table) == {"R1", "R2", "R3", "R4", "QF", "SF", "F"} for table in tables.values())


def test_score_must_be_winner_first() -> None:
    assert PlayedMatch(round="R1", winner="a", loser="b", score="3-1").sets == (3, 1)
    with pytest.raises(ValueError, match="winner first"):
        PlayedMatch(round="R1", winner="a", loser="b", score="1-3")


def test_state_rejects_unknown_keys() -> None:
    with pytest.raises(ValueError):
        TournamentState(tournament_start=date(2026, 12, 11), drawn=[])


# --- pipeline pieces --------------------------------------------------------------------------


class FakeDirectory:
    def id_of(self, name: str) -> str:
        return name


def test_categories_follow_rank_within_the_field() -> None:
    world = {"a": 3, "b": 50, "c": 7}
    bands = {"A": (1, 1), "B": (2, 3), "C": (4, 4)}
    assert categories_by_rank(["b", "x", "a", "c"], world, bands) == {
        "a": "A",
        "c": "B",
        "b": "B",
        "x": "C",  # not in the ranking: last
    }


def test_results_for_elo_skips_walkovers_and_known_matches() -> None:
    state = TournamentState(
        tournament_start=date(2026, 12, 11),
        results=[
            PlayedMatch(round="R1", winner="a", loser="b", score="3-0"),
            PlayedMatch(round="R1", winner="c", loser="d", walkover=True),
            PlayedMatch(round="R1", winner="e", loser="f", score="3-2"),
        ],
    )
    downloaded = [
        Match(date(2026, 12, 12), "e", "f", 3, 2, "majors", WORLD_CHAMPIONSHIP_ID, "last_128")
    ]
    matches = results_for_elo(state, FakeDirectory(), downloaded)
    assert [(m.winner, m.loser, m.winner_score, m.round) for m in matches] == [
        ("a", "b", 3, "last_128")
    ]
    assert matches[0].competition_id == WORLD_CHAMPIONSHIP_ID


def test_what_if_knocks_a_player_out_of_their_next_match() -> None:
    model = MatchupModel(strengths({p: 1500.0 + 100 * r for p, r in RATINGS.items()}))
    probs = build_tournament(DRAW, model, ROUNDS, knocked_out="P1").exact()
    assert probs["P1"]["QF"] == 0.0 and probs["P2"]["QF"] == 1.0
    after_win = build_tournament(
        DRAW, model, ROUNDS, results=[Result("QF", "P1", "P2")], knocked_out="P1"
    ).exact()
    assert after_win["P1"]["QF"] == 1.0 and after_win["P1"]["SF"] == 0.0


# --- team simulation --------------------------------------------------------------------------

POINTS = {"QF": {"A": 10, "F": 100}, "SF": {"A": 20, "F": 200}, "F": {"A": 40, "F": 400}}
MULTIPLIER = {"QF": 3, "SF": 3, "F": 4}


def test_score_path_adds_wins_and_captain_bonus() -> None:
    tournament = KnockoutTournament(DRAW, RATINGS, ROUNDS)
    path = [
        [("P1", "P2"), ("P3", "P4"), ("P5", "P6"), ("P8", "P7")],
        [("P1", "P3"), ("P5", "P8")],
        [("P1", "P5")],
    ]
    base, captains = score_path(path, tournament, {"P1": "A", "P8": "F"}, POINTS, MULTIPLIER)
    assert base == 10 + 100 + 20 + 40
    # P8 (category F) is the best captain while alive, even as underdog: 100 points x chance
    assert captains[0] == ("P8", 200.0)  # won: (3 - 1) x 100 extra
    assert captains[1] == ("P8", 0.0)  # captain lost the semi-final: no extra
    assert captains[2] == ("P1", 120.0)  # only P1 left: (4 - 1) x 40


def test_the_captain_i_set_replaces_the_rule_for_that_round() -> None:
    tournament = KnockoutTournament(DRAW, RATINGS, ROUNDS)
    path = [
        [("P1", "P2"), ("P3", "P4"), ("P5", "P6"), ("P8", "P7")],
        [("P1", "P3"), ("P5", "P8")],
        [("P1", "P5")],
    ]
    team = {"P1": "A", "P8": "F"}
    chosen = {"QF": "P1", "SF": "P3"}  # P3 is not in the team: no captain in the SF
    base, captains = score_path(path, tournament, team, POINTS, MULTIPLIER, chosen)
    assert base == 10 + 100 + 20 + 40  # the captain never changes the points for wins
    assert captains[0] == ("P1", 20.0)  # (3 - 1) x 10, not the rule's pick P8
    assert captains[1] is None
    assert captains[2] == ("P1", 120.0)  # no captain set: the rule again


def test_histogram_counts_every_total_in_round_bins() -> None:
    sim = TeamSimulation(
        totals=[120.0, 180.0, 199.9, 200.0, 455.0], mean_base=0.0, mean_captain_bonus={},
        captain_picks={},
    )  # fmt: skip
    assert sim.histogram(100) == (100, [3, 1, 0, 1])


def test_no_captain_when_the_team_is_out() -> None:
    tournament = KnockoutTournament(DRAW, RATINGS, ROUNDS)
    path = [[("P1", "P2"), ("P3", "P4"), ("P5", "P6"), ("P7", "P8")], [("P1", "P3"), ("P5", "P7")]]
    path.append([("P1", "P5")])
    _, captains = score_path(path, tournament, {"P2": "A"}, POINTS, MULTIPLIER)
    assert captains == [("P2", 0.0), None, None]


def test_simulated_team_points_match_exact_expectation() -> None:
    tournament = KnockoutTournament(DRAW, RATINGS, ROUNDS)
    team = {"P1": "A", "P4": "F", "P6": "F"}
    sim = simulate_team(tournament, team, POINTS, MULTIPLIER, n_simulations=20_000, seed=5)
    exact = tournament.exact()
    expected = sum(expected_points(exact[p], cat, POINTS) for p, cat in team.items())
    assert sim.mean_base == pytest.approx(expected, rel=0.03)
    assert sim.mean_total == pytest.approx(sim.mean_base + sum(sim.mean_captain_bonus.values()))
    assert sim.percentile(10) <= sim.mean_total <= sim.percentile(90)
    assert sum(sim.captain_picks["QF"].values()) == 20_000


# --- Elo options from experiment 011 (off by default) -----------------------------------------


def test_new_inactivity_options_are_off_by_default() -> None:
    config = EloConfig()
    assert config.inactivity_max_loss is None and config.return_boost_days is None


def test_decay_cap_limits_the_loss() -> None:
    capped = EloConfig(inactivity_max_loss=0.25)
    assert capped.after_break(2000.0, 2000, target=1400.0) == pytest.approx(1850.0)
    assert capped.after_break(2000.0, 90, target=1400.0) == EloConfig().after_break(
        2000.0, 90, target=1400.0
    )


def test_comeback_boost_makes_first_matches_back_count_more() -> None:
    def rating_after_comeback(config: EloConfig) -> float:
        elo = EloRatings(config)
        elo.update(Match(date(2026, 1, 1), "a", "b", tier="players_championship"))
        elo.update(Match(date(2026, 1, 2), "c", "d", tier="players_championship"))
        before = elo.ratings["a"]
        elo.update(Match(date(2026, 6, 1), "a", "c", tier="players_championship"))
        return elo.ratings["a"] - before

    no_decay = EloConfig(inactivity_grace_days=None, seed_until=None, mov_weight=0.0)
    boosted = EloConfig(
        inactivity_grace_days=None,
        seed_until=None,
        mov_weight=0.0,
        return_boost_days=90,
        return_boost_multiplier=2.0,
        return_boost_matches=1,
    )
    assert rating_after_comeback(boosted) == pytest.approx(2 * rating_after_comeback(no_decay))


# --- team choice with the captain in mind (experiment 013) ------------------------------------


def test_path_summary_scores_any_team_like_score_path() -> None:
    from scoracle.games.darts_manager import summarise_path, team_total

    tournament = KnockoutTournament(DRAW, RATINGS, ROUNDS)
    pool = {"P1": "A", "P4": "F", "P6": "F", "P8": "F"}
    for path in tournament.simulate_paths(200, seed=11):
        summary = summarise_path(path, tournament, pool, POINTS, MULTIPLIER)
        for team in ({"P1": "A", "P8": "F"}, {"P4": "F", "P6": "F"}, pool):
            base, captains = score_path(path, tournament, team, POINTS, MULTIPLIER)
            expected = base + sum(captain[1] for captain in captains if captain)
            assert team_total(summary, team) == pytest.approx(expected)


def test_improve_team_only_swaps_within_a_category_and_never_gets_worse() -> None:
    from scoracle.games.darts_manager import improve_team, mean_team_total, summarise_path

    tournament = KnockoutTournament(DRAW, RATINGS, ROUNDS)
    pool = {"P1": "A", "P2": "A", "P7": "F", "P8": "F", "P4": "F"}
    summaries = [
        summarise_path(path, tournament, pool, POINTS, MULTIPLIER)
        for path in tournament.simulate_paths(2_000, seed=3)
    ]
    start = {"P2": "A", "P8": "F"}  # deliberately the weaker player of each category
    better = improve_team(summaries, start, pool)
    assert sorted(better.values()) == ["A", "F"]
    assert better["P1"] == "A"  # the strongest player replaces P2
    assert mean_team_total(summaries, better) > mean_team_total(summaries, start)


# --- ratings that move during a simulated tournament (experiment 014) -------------------------


def live_model() -> MatchupModel:
    return MatchupModel(strengths({p: 1500.0 + 300 * r for p, r in RATINGS.items()}))


def test_live_ratings_start_from_the_normal_forecast() -> None:
    from scoracle.sports.darts.forecast import LiveElo

    model = live_model()
    live = LiveElo(model, [rnd.format for rnd in ROUNDS])
    assert live.probability("P1", "P8", 0) == model.match_probability("P1", "P8", ROUNDS[0].format)


def test_a_simulated_win_makes_the_winner_stronger_until_reset() -> None:
    from scoracle.sports.darts.forecast import LiveElo

    live = LiveElo(live_model(), [rnd.format for rnd in ROUNDS])
    before = live.probability("P8", "P6", 1)
    live.record("P8", "P7")
    assert live.gained["P8"] == pytest.approx(48 * (1 - 1 / (1 + 10 ** (30 / 400))))
    assert live.probability("P8", "P6", 1) > before
    assert live.probability("P6", "P8", 1) < 1 - before
    live.reset()
    assert live.probability("P8", "P6", 1) == before


def test_live_simulation_keeps_real_results_and_leaves_exact_alone() -> None:
    model = live_model()
    played = [Result("QF", "P8", "P7")]
    fixed = build_tournament(DRAW, model, ROUNDS, played)
    live = build_tournament(DRAW, model, ROUNDS, played, live=True)
    static_probs, live_probs = fixed.simulate(2_000, seed=2), live.simulate(2_000, seed=2)
    assert static_probs != live_probs
    assert live_probs["P8"]["QF"] == 1.0 and live_probs["P7"]["F"] == 0.0
    assert live.exact() == fixed.exact()  # the exact calculation never uses live ratings


def test_what_if_also_works_with_live_ratings() -> None:
    probs = build_tournament(DRAW, live_model(), ROUNDS, knocked_out="P1", live=True).simulate(
        500, seed=1
    )
    assert probs["P1"]["QF"] == 0.0 and probs["P2"]["QF"] == 1.0
