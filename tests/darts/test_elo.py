import random
from dataclasses import replace
from datetime import date
from math import log

import pytest

from scoracle.sports.darts.calibration import (
    exact_score_log_likelihood,
    fit_scale,
    leg_probability,
    score_forecasts,
)
from scoracle.sports.darts.elo import (
    EloConfig,
    Match,
    RatedMatch,
    expected_score,
    match_level,
    run_elo,
)

DAY = date(2026, 1, 1)
# Plain Elo (same K everywhere outside majors, no provisional boost) for testing mechanics
PLAIN = EloConfig(
    k_major=32,
    k_minor=24,
    provisional_matches=0,
    inactivity_grace_days=None,
    mov_weight=0,
    elite_rating=None,
)


def test_equal_ratings_expect_half() -> None:
    assert expected_score(1500, 1500) == pytest.approx(0.5)


def test_hundred_points_is_about_64_percent() -> None:
    assert expected_score(1600, 1500) == pytest.approx(0.64, abs=0.01)


def test_upset_moves_ratings_more_than_expected_win() -> None:
    config = PLAIN  # K = 24 outside majors
    favourite_wins, _ = run_elo([Match(DAY, "fav", "dog")], config)
    # give "fav" a head start, then compare the size of the change
    elo, _ = run_elo([Match(DAY, "fav", "x")] * 10, config)
    before = elo.rating("fav")
    elo.update(Match(DAY, "dog", "fav"))
    upset_change = before - elo.rating("fav")
    assert upset_change > 12  # more than half of K
    assert favourite_wins.rating("fav") == pytest.approx(1512)  # equal ratings: K/2


def test_ratings_are_zero_sum() -> None:
    elo, _ = run_elo([Match(DAY, "a", "b"), Match(DAY, "c", "a"), Match(DAY, "b", "c")], PLAIN)
    assert sum(elo.ratings.values()) == pytest.approx(3 * 1500)


def test_world_championship_counts_as_major() -> None:
    config = PLAIN
    assert config.k_factor(Match(DAY, "a", "b", competition_id="cp_P0X9NS")) == 32
    assert config.k_factor(Match(DAY, "a", "b", tier="players_championship")) == 24


def test_k_per_level() -> None:
    config = EloConfig(k_major=32, k_tour=24, k_minor=8, provisional_matches=0)
    assert config.k_factor(Match(DAY, "a", "b", competition_id="cp_ATC49K")) == 32  # PL
    assert config.k_factor(Match(DAY, "a", "b", tier="european_tour")) == 24
    assert config.k_factor(Match(DAY, "a", "b", tier="qualifiers")) == 8


def test_newcomer_from_qualifier_starts_lower() -> None:
    config = EloConfig(start_minor=1400)
    elo, history = run_elo([Match(DAY, "new", "old", tier="qualifiers")], config)
    assert history[0].winner_rating == 1400
    tour_elo, _ = run_elo([Match(DAY, "a", "b", tier="players_championship")], config)
    assert tour_elo.rating("b") < 1500  # tour newcomers start at the normal value


def test_provisional_k_lets_newcomers_move_faster() -> None:
    config = EloConfig(provisional_matches=20, provisional_multiplier=2.0)
    assert config.k_factor(Match(DAY, "a", "b", tier="european_tour"), matches_played=5) == 48
    assert config.k_factor(Match(DAY, "a", "b", tier="european_tour"), matches_played=25) == 24


def test_inactivity_can_be_switched_off() -> None:
    assert PLAIN.after_break(1800, days_off=1000) == 1800
    assert EloConfig().after_break(1800, days_off=1000) < 1800  # on by default (exp. 004)


def test_inactivity_decays_towards_target() -> None:
    config = EloConfig(inactivity_grace_days=60, inactivity_half_life_days=180)
    assert config.after_break(1800, days_off=30) == 1800  # within grace period
    assert config.after_break(1800, days_off=60 + 180) == pytest.approx(1650)  # half the gap
    assert config.after_break(1300, days_off=60 + 180) == pytest.approx(1400)  # up, too


def test_returning_player_is_rated_with_decay() -> None:
    config = replace(PLAIN, inactivity_grace_days=0, inactivity_half_life_days=100)
    elo, _ = run_elo([Match(DAY, "a", "b")], config)
    rating_after_win = elo.rating("a")
    later = date(2026, 4, 11)  # 100 days later
    _, history = run_elo([Match(DAY, "a", "b"), Match(later, "a", "c")], config)
    assert history[1].winner_rating == pytest.approx(1500 + (rating_after_win - 1500) / 2)
    assert history[1].winner_days_off == 100


def test_results_against_newcomers_count_less() -> None:
    config = replace(PLAIN, opponent_experience_matches=20)
    match = Match(DAY, "a", "b", tier="european_tour")
    assert config.k_factor(match, 100, opponent_matches=5) == pytest.approx(24 * 5 / 20)
    assert config.k_factor(match, 100, opponent_matches=50) == 24


def test_same_day_matches_are_processed_in_round_order() -> None:
    final = Match(DAY, "a", "b", round="final")
    quarter = Match(DAY, "a", "c", round="quarter_final")
    _, history = run_elo([final, quarter], PLAIN)  # given in the wrong order
    assert [r.match.round for r in history] == ["quarter_final", "final"]


def test_history_holds_pre_match_ratings() -> None:
    _, history = run_elo([Match(DAY, "a", "b"), Match(date(2026, 1, 2), "a", "b")])
    assert history[0].rating_gap == 0
    assert history[1].rating_gap > 0


def test_exact_score_likelihood_by_hand() -> None:
    # race to 2, loser wins 1: C(2, 1) * p^2 * q
    p = 0.6
    expected = 2 * p**2 * 0.4
    assert exact_score_log_likelihood(p, 2, 1) == pytest.approx(log(expected))


def test_fit_scale_recovers_known_scale() -> None:
    # Simulate leg-format matches with a known scale, then fit it back.
    rng = random.Random(0)
    true_scale = 800.0
    matches = []
    for _ in range(3000):
        gap = rng.uniform(-300, 300)
        p = leg_probability(gap, true_scale)
        a = b = 0
        while a < 6 and b < 6:
            if rng.random() < p:
                a += 1
            else:
                b += 1
        winner_gap, w, lo = (gap, a, b) if a == 6 else (-gap, b, a)
        matches.append(RatedMatch(Match(DAY, "w", "l", w, lo), winner_gap, 0.0))
    assert fit_scale(matches) == pytest.approx(true_scale, rel=0.1)


def test_coin_flip_scores() -> None:
    score = score_forecasts([0.5, 0.5])
    assert score.log_loss == pytest.approx(0.693, abs=0.001)
    assert score.brier == pytest.approx(0.25)


def test_wdf_events_are_minor_even_under_a_pdc_competition_id() -> None:
    wdf = Match(DAY, "a", "b", tier="wdf_platinum", competition_id="cp_P0X9NS")
    assert match_level(wdf) == "minor"
    assert match_level(Match(DAY, "a", "b", tier="tour_other", competition_id="cp_P0X9NS")) == (
        "major"
    )


def test_cross_pool_minor_match_uses_its_own_k() -> None:
    config = replace(PLAIN, k_minor=8, k_cross_pool=24, tour_player_matches=2)
    tour = [Match(DAY, "pro", "x", tier="players_championship")] * 2
    elo, _ = run_elo(tour, config)
    assert elo.is_tour_player("pro") and not elo.is_tour_player("amateur")
    before = elo.rating("pro")
    rated = elo.update(Match(DAY, "amateur", "pro", tier="qualifiers"))
    expected_change = 24 * (1 - expected_score(rated.winner_rating, rated.loser_rating))
    assert before - elo.rating("pro") == pytest.approx(expected_change)
    assert rated.loser_tour_matches == 2


def test_margin_of_victory_can_be_switched_off() -> None:
    assert PLAIN.margin_multiplier(Match(DAY, "a", "b", 6, 0), winner_gap=0) == 1.0


def test_whitewash_counts_more_than_last_leg_win() -> None:
    config = EloConfig(mov_weight=1.0)
    whitewash = config.margin_multiplier(Match(DAY, "a", "b", 6, 0), winner_gap=0)
    close = config.margin_multiplier(Match(DAY, "a", "b", 6, 5), winner_gap=0)
    assert whitewash == pytest.approx(1.5)
    assert close < 1.0 < whitewash


def test_favourites_get_less_credit_for_a_big_win() -> None:
    config = EloConfig(mov_weight=1.0)
    match = Match(DAY, "a", "b", 6, 0)
    assert config.margin_multiplier(match, winner_gap=400) < config.margin_multiplier(match, 0)


def test_elite_players_use_a_lower_k() -> None:
    config = replace(PLAIN, elite_rating=2000, elite_k_multiplier=0.5)
    match = Match(DAY, "a", "b", tier="european_tour")
    assert config.k_factor(match, own_rating=2100) == 12
    assert config.k_factor(match, own_rating=1900) == 24
    assert PLAIN.k_factor(match, own_rating=2100) == 24  # off by default
