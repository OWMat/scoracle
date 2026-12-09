from datetime import date

import pytest

from scoracle.sports.darts.elo import Match, RatedMatch
from scoracle.sports.darts.stage import is_stage, stage_adjusted_gaps, stage_offsets

DAY = date(2026, 1, 1)


def stage_match(winner: str, loser: str) -> RatedMatch:
    return RatedMatch(Match(DAY, winner, loser, tier="european_tour"), 1500, 1500)


def floor_match(winner: str, loser: str) -> RatedMatch:
    return RatedMatch(Match(DAY, winner, loser, tier="players_championship"), 1500, 1500)


def test_stage_and_floor() -> None:
    assert is_stage(Match(DAY, "a", "b", competition_id="cp_P0X9NS"))
    assert is_stage(Match(DAY, "a", "b", tier="european_tour"))
    assert not is_stage(Match(DAY, "a", "b", tier="players_championship"))


def test_off_means_plain_gaps() -> None:
    history = [stage_match("a", "b"), stage_match("a", "b")]
    assert stage_adjusted_gaps(history, k_stage=0) == [0, 0]


def test_stage_winner_builds_an_offset_used_only_on_stage() -> None:
    history = [stage_match("a", "b"), stage_match("a", "b"), floor_match("a", "b")]
    gaps = stage_adjusted_gaps(history, k_stage=10)
    assert gaps[0] == 0  # nothing learned yet
    assert gaps[1] == pytest.approx(10)  # +5 for a, -5 for b after one even stage match
    assert gaps[2] == 0  # floor match: no stage offset


def test_offsets_are_zero_sum() -> None:
    history = [stage_match("a", "b"), stage_match("c", "a"), stage_match("b", "c")]
    assert sum(stage_offsets(history, k_stage=8).values()) == pytest.approx(0)
