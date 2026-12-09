import pytest

from scoracle.sports.darts.match import MatchFormat
from scoracle.sports.darts.tournament import KnockoutTournament, Round, leg_win_probability

ROUNDS_8 = [
    Round("QF", MatchFormat(sets_to_win=5)),
    Round("SF", MatchFormat(sets_to_win=6)),
    Round("F", MatchFormat(sets_to_win=7)),
]
DRAW_8 = [f"P{i}" for i in range(1, 9)]
RATINGS_8 = {player: 0.1 * (8 - i) for i, player in enumerate(DRAW_8)}  # P1 strongest


def make_tournament() -> KnockoutTournament:
    return KnockoutTournament(DRAW_8, RATINGS_8, ROUNDS_8)


def test_equal_ratings_mean_even_legs() -> None:
    assert leg_win_probability(1.3, 1.3) == pytest.approx(0.5)


def test_exact_round_probabilities_sum_to_number_of_matches() -> None:
    probs = make_tournament().exact()
    for matches, rnd in zip([4, 2, 1], ROUNDS_8, strict=True):
        assert sum(p[rnd.name] for p in probs.values()) == pytest.approx(matches)


def test_two_player_bracket_matches_match_maths() -> None:
    rounds = [Round("F", MatchFormat(sets_to_win=7))]
    tournament = KnockoutTournament(["A", "B"], {"A": 0.3, "B": 0.0}, rounds)
    assert tournament.exact()["A"]["F"] == pytest.approx(tournament.win_probability("A", "B", 0))


def test_stronger_player_wins_more_often() -> None:
    probs = make_tournament().exact()
    assert probs["P1"]["F"] > probs["P2"]["F"] > probs["P8"]["F"]


def test_monte_carlo_agrees_with_exact() -> None:
    tournament = make_tournament()
    exact = tournament.exact()
    simulated = tournament.simulate(n_simulations=20_000, seed=42)
    for player in DRAW_8:
        for rnd in ROUNDS_8:
            assert simulated[player][rnd.name] == pytest.approx(exact[player][rnd.name], abs=0.015)


def test_simulation_is_reproducible_with_seed() -> None:
    tournament = make_tournament()
    assert tournament.simulate(1_000, seed=7) == tournament.simulate(1_000, seed=7)


def test_draw_size_must_fit_rounds() -> None:
    with pytest.raises(ValueError, match="need 8 players"):
        KnockoutTournament(DRAW_8[:6], RATINGS_8, ROUNDS_8)


def test_every_player_needs_a_rating() -> None:
    ratings = {p: r for p, r in RATINGS_8.items() if p != "P3"}
    with pytest.raises(ValueError, match="P3"):
        KnockoutTournament(DRAW_8, ratings, ROUNDS_8)
