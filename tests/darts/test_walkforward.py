from datetime import date

import pytest

from scoracle.sports.darts.elo import Match, RatedMatch
from scoracle.sports.darts.walkforward import (
    add_months,
    evaluation_group,
    format_aware_probability,
    quarterly_folds,
    shrink_factor,
    walk_forward,
)


def test_groups() -> None:
    day = date(2026, 1, 1)
    assert evaluation_group(Match(day, "a", "b", competition_id="cp_P0X9NS")) == (
        "World Championship"
    )
    assert evaluation_group(Match(day, "a", "b", tier="players_championship")) == (
        "Players Championship"
    )
    assert evaluation_group(Match(day, "a", "b", tier="qualifiers")) is None


def test_equal_players_are_even_in_any_format() -> None:
    day = date(2026, 1, 1)
    leg_match = Match(day, "a", "b", 6, 4, tier="players_championship")
    wc_match = Match(day, "a", "b", 4, 2, competition_id="cp_P0X9NS", round="last_16")
    assert format_aware_probability(0, leg_match, 1000) == pytest.approx(0.5)
    assert format_aware_probability(0, wc_match, 1000) == pytest.approx(0.5)


def test_longer_race_gives_favourite_more() -> None:
    day = date(2026, 1, 1)
    short = Match(day, "a", "b", 4, 2, tier="players_championship")
    long = Match(day, "a", "b", 10, 2, tier="players_championship")
    assert format_aware_probability(200, long, 1000) > format_aware_probability(200, short, 1000)


def test_set_format_major_without_known_sets_is_skipped() -> None:
    grand_prix = Match(date(2026, 1, 1), "a", "b", 3, 1, competition_id="cp_7B1KJZ")
    assert format_aware_probability(100, grand_prix, 1000) is None


def test_shrink_keeps_more_of_the_gap_for_experienced_players() -> None:
    m = Match(date(2026, 1, 1), "a", "b")
    newcomer = RatedMatch(m, 1600, 1500, winner_matches=200, loser_matches=5)
    veterans = RatedMatch(m, 1600, 1500, winner_matches=200, loser_matches=200)
    assert shrink_factor(newcomer, 20) == pytest.approx(5 / 25)
    assert shrink_factor(veterans, 20) > 0.9
    assert shrink_factor(newcomer, 0) == 1.0


def test_only_test_window_is_scored() -> None:
    matches = [
        Match(date(2025, 1, d), "a", "b", 6, 3, tier="players_championship") for d in range(1, 29)
    ] + [Match(date(2025, 8, 1), "a", "b", 6, 5, tier="players_championship")]
    result = walk_forward(matches, scale_fit_from=date(2025, 1, 1), test_from=date(2025, 7, 1))
    assert len(result.predictions) == 1
    assert isinstance(result.predictions[0].rated, RatedMatch)
    assert result.scores()["All"]["coin flip"].n == 1


def test_quarterly_folds_cover_the_period_without_overlap() -> None:
    folds = quarterly_folds(start=date(2025, 7, 1), end=date(2026, 11, 2), fit_months=4)
    assert [f.test_from for f in folds][:2] == [date(2025, 7, 1), date(2025, 10, 1)]
    assert folds[0].fit_from == date(2025, 3, 1)
    assert folds[-1].test_to == date(2026, 11, 2)
    for earlier, later in zip(folds, folds[1:], strict=False):
        assert earlier.test_to < later.test_from


def test_add_months_crosses_year() -> None:
    assert add_months(date(2025, 11, 15), 3) == date(2026, 2, 1)
    assert add_months(date(2026, 2, 1), -4) == date(2025, 10, 1)
