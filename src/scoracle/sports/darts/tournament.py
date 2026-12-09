"""Knockout tournament: how likely is each player to win a match in each round?

Two ways to get the same answer:
- `simulate`: Monte Carlo. Play the whole bracket many times with random outcomes and count.
  Flexible: `play_once` returns a whole tournament, so anything that depends on several
  players at once (a Scorito team's total, the best captain per round) can be measured.
- `exact`: dynamic programming over the bracket. Exact and fast for per-player
  probabilities, and a check that the simulation is correct.

Where the match probabilities come from is pluggable:
- `ratings`: one number per player on the "leg logit" scale. The chance that A wins a leg
  against B is logistic(rating_A - rating_B): a difference of 0 means 50%, 0.4 about 60%.
- `match_model`: any function (a, b, round_index) -> P(a beats b). The forecast layer uses
  this for corrections between specific pairs of players and for bookmaker odds.

With `live` ratings, strengths also move *during* each simulated tournament: after every
simulated match the winner gets a little stronger, as the Elo would do with a real result.
That only works in the simulation; the exact method always uses fixed strengths.

Matches that have already been played are passed as `results`. Their winner is then fixed,
so both methods answer "what happens from here?" (re-running between rounds).
"""

import random
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from math import exp
from typing import Protocol

from scoracle.sports.darts.match import MatchFormat, match_win_probability

# player -> round name -> probability of winning their match in that round
RoundProbabilities = dict[str, dict[str, float]]
# (a, b, round_index) -> probability that a beats b in that round's format
MatchModel = Callable[[str, str, int], float]
# One played tournament: per round, the (winner, loser) of every match in bracket order
TournamentPath = list[list[tuple[str, str]]]


@dataclass(frozen=True)
class Round:
    name: str
    format: MatchFormat


@dataclass(frozen=True)
class Result:
    """A match that has been played (or decided by a walkover)."""

    round: str
    winner: str
    loser: str


class LiveRatings(Protocol):
    """Strengths that change during one simulated tournament (see `forecast.LiveElo`)."""

    def reset(self) -> None:
        """Start a new simulated tournament: forget everything learned in the last one."""

    def probability(self, a: str, b: str, round_index: int) -> float:
        """P(a beats b), given what has happened so far in this simulated tournament."""

    def record(self, winner: str, loser: str) -> None:
        """A simulated match has been played: update the strengths."""


def leg_win_probability(rating_a: float, rating_b: float) -> float:
    """Chance that A wins a single leg against B, from their ratings."""
    return 1.0 / (1.0 + exp(-(rating_a - rating_b)))


class KnockoutTournament:
    """A single-elimination bracket where draw[0] plays draw[1], draw[2] plays draw[3], etc.
    and the winners meet in the same order in the next round."""

    def __init__(
        self,
        draw: list[str],
        ratings: dict[str, float] | None,
        rounds: list[Round],
        match_model: MatchModel | None = None,
        results: Sequence[Result] = (),
        live: LiveRatings | None = None,
    ) -> None:
        if len(draw) != 2 ** len(rounds):
            raise ValueError(
                f"{len(rounds)} rounds need {2 ** len(rounds)} players, got {len(draw)}"
            )
        if len(set(draw)) != len(draw):
            raise ValueError("a player appears more than once in the draw")
        if match_model is None:
            if ratings is None:
                raise ValueError("give either ratings or a match_model")
            missing = set(draw) - set(ratings)
            if missing:
                raise ValueError(f"no rating for: {sorted(missing)}")
        self.draw = draw
        self.ratings = ratings
        self.rounds = rounds
        self.match_model = match_model
        self.live = live
        self._cache: dict[tuple[str, str, int], float] = {}
        self._decided = self._check_results(results)

    def _check_results(self, results: Sequence[Result]) -> dict[tuple[int, frozenset[str]], str]:
        """Check that the results fit the bracket and return them as (round, pair) -> winner.

        A result is only accepted if both players really meet in that round: they are in the
        draw, they won all their earlier matches, and they sit in the same part of the bracket.
        """
        round_index = {rnd.name: i for i, rnd in enumerate(self.rounds)}
        position = {player: i for i, player in enumerate(self.draw)}
        won: set[tuple[int, str]] = set()
        decided: dict[tuple[int, frozenset[str]], str] = {}
        for res in sorted(results, key=lambda r: round_index.get(r.round, -1)):
            if res.round not in round_index:
                raise ValueError(f"unknown round '{res.round}' in results")
            r = round_index[res.round]
            for player in (res.winner, res.loser):
                if player not in position:
                    raise ValueError(f"result for {player}, who is not in the draw")
                if r > 0 and (r - 1, player) not in won:
                    raise ValueError(
                        f"{player} has a {res.round} result but no win in {self.rounds[r - 1].name}"
                    )
            # In round r, the bracket is split into blocks of 2^(r+1) neighbouring slots;
            # two players meet if they share a block but come from different halves of it.
            same_match = position[res.winner] >> (r + 1) == position[res.loser] >> (r + 1)
            other_half = position[res.winner] >> r != position[res.loser] >> r
            if not (same_match and other_half):
                raise ValueError(
                    f"{res.winner} and {res.loser} cannot meet in {res.round} in this draw"
                )
            pair = frozenset((res.winner, res.loser))
            if (r, pair) in decided:
                raise ValueError(f"two results for {res.winner} v {res.loser} in {res.round}")
            decided[(r, pair)] = res.winner
            won.add((r, res.winner))
        return decided

    def win_probability(self, a: str, b: str, round_index: int) -> float:
        """Chance that A beats B in the given round (1 or 0 if the match was already played)."""
        key = (a, b, round_index)
        if key not in self._cache:
            winner = self._decided.get((round_index, frozenset((a, b))))
            if winner is not None:
                self._cache[key] = 1.0 if winner == a else 0.0
            elif self.match_model is not None:
                self._cache[key] = self.match_model(a, b, round_index)
            else:
                p_leg = leg_win_probability(self.ratings[a], self.ratings[b])
                self._cache[key] = match_win_probability(p_leg, self.rounds[round_index].format)
        return self._cache[key]

    def fixtures(self) -> list[tuple[int, str, str]]:
        """Matches whose two players are known but which have not been played yet,
        as (round_index, a, b). Before the tournament: all of round 1."""
        open_matches = []
        alive: list[str | None] = list(self.draw)
        for r in range(len(self.rounds)):
            winners: list[str | None] = []
            for a, b in zip(alive[0::2], alive[1::2], strict=True):
                if a is None or b is None:
                    winners.append(None)
                    continue
                winner = self._decided.get((r, frozenset((a, b))))
                if winner is None:
                    open_matches.append((r, a, b))
                winners.append(winner)
            alive = winners
        return open_matches

    def play_once(self, rng: random.Random) -> TournamentPath:
        """Play the whole tournament once with random outcomes."""
        if self.live is not None:
            return self._play_once_live(rng)
        path: TournamentPath = []
        alive = self.draw
        for r in range(len(self.rounds)):
            played = []
            for a, b in zip(alive[0::2], alive[1::2], strict=True):
                a_wins = rng.random() < self.win_probability(a, b, r)
                played.append((a, b) if a_wins else (b, a))
            path.append(played)
            alive = [winner for winner, _ in played]
        return path

    def _play_once_live(self, rng: random.Random) -> TournamentPath:
        """Like `play_once`, but strengths move after every simulated match. Matches that
        were really played keep their result and teach the live ratings nothing new: the
        ratings they start from already include them."""
        live = self.live
        live.reset()
        path: TournamentPath = []
        alive = self.draw
        for r in range(len(self.rounds)):
            played = []
            for a, b in zip(alive[0::2], alive[1::2], strict=True):
                decided = self._decided.get((r, frozenset((a, b))))
                if decided is not None:
                    played.append((a, b) if decided == a else (b, a))
                    continue
                a_wins = rng.random() < live.probability(a, b, r)
                played.append((a, b) if a_wins else (b, a))
                live.record(*played[-1])
            path.append(played)
            alive = [winner for winner, _ in played]
        return path

    def simulate_paths(
        self, n_simulations: int = 10_000, seed: int | None = None
    ) -> Iterator[TournamentPath]:
        """Monte Carlo as a stream of whole tournaments, one at a time (little memory)."""
        rng = random.Random(seed)
        for _ in range(n_simulations):
            yield self.play_once(rng)

    def simulate(self, n_simulations: int = 10_000, seed: int | None = None) -> RoundProbabilities:
        """Monte Carlo: play the tournament n times and count match wins per round."""
        wins = {player: [0] * len(self.rounds) for player in self.draw}
        for path in self.simulate_paths(n_simulations, seed):
            for r, played in enumerate(path):
                for winner, _ in played:
                    wins[winner][r] += 1
        return {
            player: {
                rnd.name: count / n_simulations
                for rnd, count in zip(self.rounds, counts, strict=True)
            }
            for player, counts in wins.items()
        }

    def exact(self) -> RoundProbabilities:
        """Exact probabilities via dynamic programming.

        Each slot in the bracket holds a distribution: who comes out of it, with what chance.
        Two neighbouring slots combine into one: A comes out if A came out of its own side
        and then beats whoever comes out of the other side.
        """
        result: RoundProbabilities = {player: {} for player in self.draw}
        slots: list[dict[str, float]] = [{player: 1.0} for player in self.draw]
        for r, rnd in enumerate(self.rounds):
            merged = []
            for left, right in zip(slots[0::2], slots[1::2], strict=True):
                node = self._play_off(left, right, r) | self._play_off(right, left, r)
                for player, prob in node.items():
                    result[player][rnd.name] = prob
                merged.append(node)
            slots = merged
        return result

    def _play_off(
        self, side: dict[str, float], other: dict[str, float], round_index: int
    ) -> dict[str, float]:
        """For each player on `side`: P(reaches this match) * P(beats the other side)."""
        return {
            a: p_a * sum(p_b * self.win_probability(a, b, round_index) for b, p_b in other.items())
            for a, p_a in side.items()
        }
