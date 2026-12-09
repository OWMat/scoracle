import pytest

from scoracle.sports.darts.match import (
    MatchFormat,
    leg_probability_from_match,
    match_win_probability,
    race_win_probability,
    set_win_probability,
)

FIRST_ROUND = MatchFormat(sets_to_win=3)  # best of 5 sets
FINAL = MatchFormat(sets_to_win=7)  # best of 13 sets


def test_race_to_one_is_just_p() -> None:
    assert race_win_probability(0.3, 1) == pytest.approx(0.3)


def test_race_to_two_by_hand() -> None:
    # Win-win, or one loss in the first two then a win: p^2 + 2 * p^2 * q
    p, q = 0.6, 0.4
    assert race_win_probability(p, 2) == pytest.approx(p**2 + 2 * p**2 * q)


@pytest.mark.parametrize("wins_needed", [1, 3, 7])
def test_equal_players_have_even_chances(wins_needed: int) -> None:
    assert race_win_probability(0.5, wins_needed) == pytest.approx(0.5)


@pytest.mark.parametrize("p", [0.0, 0.2, 0.55, 1.0])
def test_both_players_probabilities_add_to_one(p: float) -> None:
    assert match_win_probability(p, FINAL) + match_win_probability(1 - p, FINAL) == (
        pytest.approx(1.0)
    )


def test_set_probability_by_hand() -> None:
    # Race to 3 legs: p^3 * (1 + 3q + 6q^2)
    p, q = 0.6, 0.4
    assert set_win_probability(p) == pytest.approx(p**3 * (1 + 3 * q + 6 * q**2))


def test_longer_matches_magnify_an_edge() -> None:
    p_leg = 0.55
    short = match_win_probability(p_leg, FIRST_ROUND)
    long = match_win_probability(p_leg, FINAL)
    assert p_leg < short < long


def test_leg_probability_round_trip() -> None:
    p_leg = leg_probability_from_match(0.7, FIRST_ROUND)
    assert match_win_probability(p_leg, FIRST_ROUND) == pytest.approx(0.7)


def test_invalid_probability_is_rejected() -> None:
    with pytest.raises(ValueError):
        race_win_probability(1.2, 3)
