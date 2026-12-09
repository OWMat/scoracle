from datetime import date, timedelta

import pytest

from scoracle.sports.darts.elo import EloConfig, Match, run_elo
from scoracle.sports.darts.seed import fit_bradley_terry, outsider_start

DAY = date(2025, 1, 1)


def test_equal_records_give_equal_ratings() -> None:
    ratings = fit_bradley_terry([Match(DAY, "a", "b"), Match(DAY, "b", "a")])
    assert ratings["a"] == pytest.approx(ratings["b"])


def test_batch_fit_links_two_pools_through_bridge_matches() -> None:
    # Pros only play pros, amateurs only amateurs, each pool balanced inside itself...
    pros = [
        Match(DAY, "p1", "p2", tier="players_championship"),
        Match(DAY, "p2", "p1", tier="players_championship"),
    ] * 10
    amateurs = [
        Match(DAY, "a1", "a2", tier="qualifiers"),
        Match(DAY, "a2", "a1", tier="qualifiers"),
    ] * 10
    # ...but in the few matches between the pools, the pro wins most of the time.
    bridge = [Match(DAY, "p1", "a1", tier="qualifiers")] * 4 + [
        Match(DAY, "a1", "p1", tier="qualifiers")
    ]
    ratings = fit_bradley_terry(pros + amateurs + bridge)
    assert min(ratings["p1"], ratings["p2"]) > max(ratings["a1"], ratings["a2"]) + 100
    assert outsider_start(pros + amateurs + bridge, ratings) < 1500


def test_seeded_elo_starts_from_batch_ratings_and_newcomers_from_outsider_level() -> None:
    seed_period = [
        Match(DAY + timedelta(days=i), "pro", "am", tier="qualifiers") for i in range(5)
    ] + [
        Match(DAY, "pro", "pro2", tier="players_championship"),
        Match(DAY, "pro2", "pro", tier="players_championship"),
    ]
    later = [Match(date(2025, 4, 1), "newbie", "pro", tier="qualifiers")]
    elo, history = run_elo(seed_period + later, EloConfig(seed_until=date(2025, 3, 1)))
    assert len(history) == 1  # seed-period matches are not replayed
    assert history[0].loser_rating > 1500 > history[0].winner_rating  # pro high, newbie low
    assert elo.matches_played["pro"] == 8
