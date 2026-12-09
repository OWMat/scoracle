"""Elo ratings for darts players, built from match results.

Every player starts with a rating. Before a match, the rating gap gives the expected result;
afterwards ratings move by K * (actual - expected). An upset moves ratings a lot, an expected
result only a little.

The defaults of `EloConfig` are the frozen model v1.3.1:
- starting ratings from a Bradley-Terry fit on the first four months (experiment 007);
- K per level: 48 for majors, 24 for tour events, 8 for minor events (experiments 002, 004);
- a smaller K (x 0.75) for players rated 2000 or more (experiment 009);
- K scaled by the margin of victory, damped for favourites (experiment 008);
- after 60 days without a match, a rating drifts towards the outsider level (experiment 004).

The other options are off by default; they were tested in experiments and not adopted.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

WORLD_CHAMPIONSHIP_ID = "cp_P0X9NS"  # DartsAPI competition ids
MAJOR_COMPETITIONS = frozenset(
    {
        WORLD_CHAMPIONSHIP_ID,
        "cp_57QDTM",  # European Championship
        "cp_982DPC",  # Grand Slam
        "cp_ASGJV0",  # Masters
        "cp_AYNEY5",  # Players Championship Finals
        "cp_ATC49K",  # Premier League
        "cp_8MAGNP",  # UK Open
        "cp_7B1KJZ",  # World Grand Prix
        "cp_KP914R",  # World Matchplay
        # Not cp_BFTQZQ: listed under PDC majors by DartsAPI, but it holds the amateur WDF
        # World Masters (Oct 2025). Found in experiment 006.
        "cp_X645YM",  # World Series of Darts Finals
    }
)
TOUR_TIERS = frozenset({"players_championship", "european_tour", "world_series"})

Level = Literal["major", "tour", "minor"]


@dataclass(frozen=True)
class Match:
    played_on: date
    winner: str
    loser: str
    winner_score: int | None = None
    loser_score: int | None = None
    tier: str | None = None
    competition_id: str | None = None
    round: str | None = None


def match_level(match: Match) -> Level:
    if match.tier and match.tier.startswith("wdf"):
        return "minor"  # WDF (amateur) events, even when filed under a PDC competition id
    if match.competition_id in MAJOR_COMPETITIONS or match.tier == "majors":
        return "major"
    if match.tier in TOUR_TIERS:
        return "tour"
    return "minor"


@dataclass(frozen=True)
class EloConfig:
    start: float = 1500.0
    k_major: float = 48.0  # experiment 004: majors count more
    k_tour: float = 24.0
    k_minor: float = 8.0  # experiment 002: qualifiers and minor events count less
    start_minor: float | None = None  # first match is minor level -> start here instead
    provisional_matches: int = 0  # first N matches use a higher K; off: neutral in exp. 006
    provisional_multiplier: float = 2.0  # ...multiplied by this (experiment 002)
    k_world_championship: float | None = None  # None = same as other majors
    # Inactivity: after `inactivity_grace_days` without a match, the rating drifts back
    # towards `inactivity_target`, losing half its distance every `inactivity_half_life_days`.
    inactivity_grace_days: int | None = 60  # None = off (experiment 004)
    inactivity_half_life_days: float = 180.0
    # None = the outsider level when seeded (v1.1, experiment 007), otherwise `start`
    inactivity_target: float | None = None
    # Experiment 011 (both off by default, so v1.3.1 is unchanged):
    # cap on the decay: a break never costs more than this share of the distance to the target.
    inactivity_max_loss: float | None = None
    # Glicko-style comeback: after a break of `return_boost_days` or more, the player's own K
    # is multiplied for their next `return_boost_matches` matches. We are less sure about
    # them, so new results count more; the rating itself is not lowered in advance.
    return_boost_days: int | None = None
    return_boost_multiplier: float = 1.5
    return_boost_matches: int = 5
    # Opponent experience (Glicko-style): a result against an opponent with fewer than N
    # matches counts proportionally less, since we barely know how strong they are.
    opponent_experience_matches: int = 0  # 0 = off
    # Cross-pool matches (experiment 007): a "tour player" has played this many tour-level
    # matches. A minor-event match between a tour player and an outsider can use its own K,
    # because exactly those matches tell Elo how the two pools compare.
    tour_player_matches: int = 30
    k_cross_pool: float | None = None  # None = same as other minor matches
    # Seeding (experiment 007): matches before `seed_until` are fitted in one batch
    # (Bradley-Terry) to get starting ratings; Elo takes over from that date. Players who
    # first appear later start at the typical rating of an outsider in that fit.
    seed_until: date | None = date(2025, 3, 1)  # data starts Nov 2024: 4-month seed period
    # Margin of victory (experiment 008): a convincing win moves ratings more. 0 = off.
    mov_weight: float = 1.5
    # Rating-dependent K (experiment 009), as FIDE does in chess: a player rated at or above
    # `elite_rating` uses K x `elite_k_multiplier`, so a few results move them less. None = off.
    elite_rating: float | None = 2000.0  # roughly the top 10
    elite_k_multiplier: float = 0.75

    def margin_multiplier(self, match: Match, winner_gap: float) -> float:
        """K multiplier from the margin, as in football and NFL Elo.

        margin = share of the race the loser failed to win: 6-0 -> 1.0, 6-5 -> 0.17.
        The multiplier is 1 + mov_weight * (margin - 0.5), so average wins keep K as is.
        A brake for favourites (NFL Elo's "autocorrelation correction") keeps strong players
        from inflating their rating by beating weak opponents heavily, as expected.
        """
        w, lo = match.winner_score, match.loser_score
        if not self.mov_weight or not w or lo is None or lo >= w:
            return 1.0
        margin = (w - lo) / w
        brake = 2.2 / (max(winner_gap, 0.0) * 0.001 + 2.2)
        return max(0.1, 1.0 + self.mov_weight * (margin - 0.5)) * brake

    def k_factor(
        self,
        match: Match,
        matches_played: int = 0,
        opponent_matches: int | None = None,
        cross_pool: bool = False,
        own_rating: float | None = None,
    ) -> float:
        level = match_level(match)
        k = {"major": self.k_major, "tour": self.k_tour, "minor": self.k_minor}[level]
        if cross_pool and level == "minor" and self.k_cross_pool is not None:
            k = self.k_cross_pool
        if self.k_world_championship is not None and match.competition_id == WORLD_CHAMPIONSHIP_ID:
            k = self.k_world_championship
        if matches_played < self.provisional_matches:
            k *= self.provisional_multiplier
        if self.opponent_experience_matches and opponent_matches is not None:
            k *= min(1.0, opponent_matches / self.opponent_experience_matches)
        is_elite = self.elite_rating is not None and own_rating is not None
        if is_elite and own_rating >= self.elite_rating:
            k *= self.elite_k_multiplier
        return k

    def after_break(self, rating: float, days_off: int, target: float | None = None) -> float:
        """Rating after a break of `days_off` days (unchanged if inactivity handling is off)."""
        if self.inactivity_grace_days is None or days_off <= self.inactivity_grace_days:
            return rating
        if target is None:
            target = self.inactivity_target if self.inactivity_target is not None else self.start
        decay = 0.5 ** ((days_off - self.inactivity_grace_days) / self.inactivity_half_life_days)
        if self.inactivity_max_loss is not None:
            decay = max(decay, 1.0 - self.inactivity_max_loss)
        return target + (rating - target) * decay

    def starting_rating(self, first_match: Match) -> float:
        if self.start_minor is not None and match_level(first_match) == "minor":
            return self.start_minor
        return self.start


@dataclass(frozen=True)
class RatedMatch:
    """A match together with both players' ratings and experience *before* it was played."""

    match: Match
    winner_rating: float
    loser_rating: float
    winner_matches: int = 0
    loser_matches: int = 0
    winner_days_off: int | None = None  # days since previous match (None = first match)
    loser_days_off: int | None = None
    winner_tour_matches: int = 0  # tour-level matches played before this one
    loser_tour_matches: int = 0

    @property
    def rating_gap(self) -> float:
        return self.winner_rating - self.loser_rating


def expected_score(rating_a: float, rating_b: float) -> float:
    """Elo's expected result for A against B (= A's win chance in a typical match)."""
    return 1.0 / (1.0 + 10 ** ((rating_b - rating_a) / 400))


@dataclass
class EloRatings:
    config: EloConfig = field(default_factory=EloConfig)
    ratings: dict[str, float] = field(default_factory=dict)
    matches_played: dict[str, int] = field(default_factory=dict)
    last_played: dict[str, date] = field(default_factory=dict)
    tour_matches: dict[str, int] = field(default_factory=dict)
    new_player_start: float | None = None  # set by seeding; otherwise config decides
    return_boost_left: dict[str, int] = field(default_factory=dict)  # boosted matches to go

    def seed(self, matches: list[Match], ratings: dict[str, float], new_start: float) -> None:
        """Start from batch-fitted ratings, as if `matches` had already been played."""
        self.ratings = dict(ratings)
        self.new_player_start = new_start
        for m in matches:
            for p in (m.winner, m.loser):
                self.matches_played[p] = self.matches_played.get(p, 0) + 1
                self.last_played[p] = m.played_on
                if match_level(m) in ("tour", "major"):
                    self.tour_matches[p] = self.tour_matches.get(p, 0) + 1

    def is_tour_player(self, player: str) -> bool:
        return self.tour_matches.get(player, 0) >= self.config.tour_player_matches

    def rating(self, player: str, on: date | None = None) -> float:
        """Current rating; with `on`, including any inactivity decay up to that day."""
        if player not in self.ratings:
            return self.config.start
        if on is None or player not in self.last_played:
            return self.ratings[player]
        days_off = (on - self.last_played[player]).days
        return self.config.after_break(self.ratings[player], days_off, self.inactivity_target())

    def inactivity_target(self) -> float:
        """Where inactive ratings drift to: the configured target, else the outsider level
        from seeding, else the starting rating."""
        if self.config.inactivity_target is not None:
            return self.config.inactivity_target
        if self.new_player_start is not None:
            return self.new_player_start
        return self.config.start

    def _use_return_boost(self, player: str) -> float:
        """K multiplier for a player in their first matches after a long break."""
        left = self.return_boost_left.get(player, 0)
        if left <= 0:
            return 1.0
        self.return_boost_left[player] = left - 1
        return self.config.return_boost_multiplier

    def update(self, match: Match) -> RatedMatch:
        """Apply one result and return the pre-match ratings."""
        days_off = {}
        for player in (match.winner, match.loser):
            if player not in self.ratings:
                self.ratings[player] = (
                    self.new_player_start
                    if self.new_player_start is not None
                    else self.config.starting_rating(match)
                )
                days_off[player] = None
            else:
                days_off[player] = (match.played_on - self.last_played[player]).days
                self.ratings[player] = self.rating(player, on=match.played_on)
                boost_days = self.config.return_boost_days
                if boost_days is not None and days_off[player] >= boost_days:
                    self.return_boost_left[player] = self.config.return_boost_matches
        winner_before, loser_before = self.ratings[match.winner], self.ratings[match.loser]
        winner_n = self.matches_played.get(match.winner, 0)
        loser_n = self.matches_played.get(match.loser, 0)
        winner_tour = self.tour_matches.get(match.winner, 0)
        loser_tour = self.tour_matches.get(match.loser, 0)
        cross_pool = self.is_tour_player(match.winner) != self.is_tour_player(match.loser)
        surprise = 1.0 - expected_score(winner_before, loser_before)
        margin = self.config.margin_multiplier(match, winner_before - loser_before)
        k_winner = self.config.k_factor(match, winner_n, loser_n, cross_pool, winner_before)
        k_loser = self.config.k_factor(match, loser_n, winner_n, cross_pool, loser_before)
        k_winner, k_loser = k_winner * margin, k_loser * margin
        k_winner *= self._use_return_boost(match.winner)
        k_loser *= self._use_return_boost(match.loser)
        self.ratings[match.winner] = winner_before + k_winner * surprise
        self.ratings[match.loser] = loser_before - k_loser * surprise
        counts_as_tour = match_level(match) in ("tour", "major")
        for player, n in ((match.winner, winner_n), (match.loser, loser_n)):
            self.matches_played[player] = n + 1
            self.last_played[player] = match.played_on
            if counts_as_tour:
                self.tour_matches[player] = self.tour_matches.get(player, 0) + 1
        return RatedMatch(
            match,
            winner_before,
            loser_before,
            winner_n,
            loser_n,
            days_off[match.winner],
            days_off[match.loser],
            winner_tour,
            loser_tour,
        )


# Order of rounds within one day. Players Championship events are played in a single day, so
# sorting by date alone could process a final before the quarter-final, letting an earlier
# forecast "see" a later result (data leakage).
ROUND_ORDER = {
    "last_512": 0,
    "last_256": 1,
    "last_160": 2,
    "last_128": 3,
    "last_96": 4,
    "round_robin": 4,
    "last_64": 5,
    "last_48": 6,
    "last_32_group": 7,
    "last_32": 7,
    "last_16": 8,
    "weekly_quarter_final": 9,
    "quarter_final": 9,
    "weekly_semi_final": 10,
    "semi_final": 10,
    "weekly_final": 11,
    "final_sub_match": 11,
    "final": 11,
}
UNKNOWN_ROUND = 5  # middle of the day


def chronological_key(match: Match) -> tuple[date, int]:
    return match.played_on, ROUND_ORDER.get(match.round or "", UNKNOWN_ROUND)


def run_elo(
    matches: Iterable[Match], config: EloConfig | None = None
) -> tuple[EloRatings, list[RatedMatch]]:
    """Process matches in date and round order. Returns final ratings and every match's
    pre-match ratings."""
    config = config or EloConfig()
    ordered = sorted(matches, key=chronological_key)
    elo = EloRatings(config)
    if config.seed_until is not None:
        from scoracle.sports.darts.seed import fit_bradley_terry, outsider_start

        seed_matches = [m for m in ordered if m.played_on < config.seed_until]
        if seed_matches:  # nothing to fit if the data starts after the seed date
            ordered = [m for m in ordered if m.played_on >= config.seed_until]
            seeds = fit_bradley_terry(seed_matches)
            elo.seed(seed_matches, seeds, outsider_start(seed_matches, seeds))
    history = [elo.update(m) for m in ordered]
    return elo, history
