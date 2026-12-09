import pytest

from scoracle.games.darts_manager import (
    PlayerValue,
    captain_advice,
    expected_points,
    pick_team,
    player_values,
)

POINTS = {"R1": {"A": 5, "F": 50}, "R2": {"A": 10, "F": 100}}


def test_expected_points_sums_over_rounds() -> None:
    probs = {"R1": 0.9, "R2": 0.6}
    assert expected_points(probs, "A", POINTS) == pytest.approx(0.9 * 5 + 0.6 * 10)


def test_outsider_in_low_category_can_be_worth_more() -> None:
    favourite = expected_points({"R1": 0.9, "R2": 0.7}, "A", POINTS)
    outsider = expected_points({"R1": 0.3, "R2": 0.1}, "F", POINTS)
    assert outsider > favourite


def test_player_values_sorted_and_skip_players_without_category() -> None:
    probs = {"X": {"R1": 0.9, "R2": 0.7}, "Y": {"R1": 0.3, "R2": 0.1}, "Z": {"R1": 0.5, "R2": 0.2}}
    values = player_values(probs, {"X": "A", "Y": "F"}, POINTS)
    assert [v.player for v in values] == ["Y", "X"]


def test_pick_team_takes_best_per_category() -> None:
    values = [
        PlayerValue("a1", "A", 10),
        PlayerValue("a2", "A", 20),
        PlayerValue("a3", "A", 5),
        PlayerValue("f1", "F", 1),
        PlayerValue("f2", "F", 3),
    ]
    team = pick_team(values, {"A": 2, "F": 1})
    assert {v.player for v in team} == {"a2", "a1", "f2"}


def test_pick_team_fails_when_category_too_small() -> None:
    with pytest.raises(ValueError, match="category F"):
        pick_team([PlayerValue("f1", "F", 1)], {"F": 2})


def test_captain_advice_prefers_value_over_safety() -> None:
    team = [PlayerValue("fav", "A", 0), PlayerValue("dog", "F", 0), PlayerValue("out", "F", 0)]
    win_prob = {"fav": 0.9, "dog": 0.35}  # "out" is eliminated
    options = captain_advice(team, win_prob, {"A": 10, "F": 100}, multiplier=3)
    assert [o.player for o in options] == ["dog", "fav"]
    assert options[0].expected_captain_points == pytest.approx(0.35 * 100 * 3)
