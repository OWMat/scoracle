"""Stage vs floor: do some players do better in the arena than their overall rating says?

Players Championship events are played on the "floor": many boards side by side, hardly any
crowd. Majors, the World Championship, the European Tour and the World Series are played on
stage, in front of a crowd and TV cameras. Tennis rating systems handle a similar effect
(surfaces) with a separate rating per surface.

We use a gentler version: every player keeps one overall Elo, plus a **stage offset** that
starts at 0 and is learned only from stage matches. For a stage match we forecast with
overall Elo + offset. The offset moves by `k_stage * (result - expected)`, so it only grows
when a player keeps beating (or missing) their expected result on stage.
"""

from collections.abc import Sequence

from scoracle.sports.darts.elo import Match, RatedMatch, expected_score, match_level

STAGE_TIERS = frozenset({"european_tour", "world_series"})


def is_stage(match: Match) -> bool:
    return match_level(match) == "major" or match.tier in STAGE_TIERS


def stage_adjusted_gaps(history: Sequence[RatedMatch], k_stage: float) -> list[float]:
    """Rating gap per match (winner minus loser), including stage offsets for stage matches.

    `history` must be in chronological order (as returned by `run_elo`). Each gap uses only
    offsets learned from earlier matches.
    """
    offsets: dict[str, float] = {}
    gaps = []
    for rated in history:
        match = rated.match
        if k_stage <= 0 or not is_stage(match):
            gaps.append(rated.rating_gap)
            continue
        winner_offset = offsets.get(match.winner, 0.0)
        loser_offset = offsets.get(match.loser, 0.0)
        gap = rated.rating_gap + winner_offset - loser_offset
        gaps.append(gap)
        change = k_stage * (1.0 - expected_score(gap, 0.0))
        offsets[match.winner] = winner_offset + change
        offsets[match.loser] = loser_offset - change
    return gaps


def stage_offsets(history: Sequence[RatedMatch], k_stage: float) -> dict[str, float]:
    """Final stage offset per player (for inspection)."""
    offsets: dict[str, float] = {}
    for rated, gap in zip(history, stage_adjusted_gaps(history, k_stage), strict=True):
        if is_stage(rated.match):
            change = k_stage * (1.0 - expected_score(gap, 0.0))
            offsets[rated.match.winner] = offsets.get(rated.match.winner, 0.0) + change
            offsets[rated.match.loser] = offsets.get(rated.match.loser, 0.0) - change
    return offsets
