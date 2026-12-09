"""From the frozen Elo ratings to match probabilities for the tournament simulation.

The layers (explained on the website's method pages, website/darts-2026/method/):

1. Elo rating -> strength on the leg scale. The conversion (`scale`) is fitted on recent
   match results, exactly as in the walk-forward evaluation.
2. Recalibration: in a match between a tour player and an outsider (fewer than 30 tour-level
   matches) the gap is multiplied by 0.90, because the Elo is slightly too sure there.
3. Bookmaker odds (optional): for a match with odds, model and market are blended. The same
   blend also shifts both players' strengths, so later rounds know about it too.
4. Leg chance -> match chance in the format of the round (`match.py`).

The Elo itself never sees odds or the recalibration: those only change the forecast.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from math import log

from scoracle.sports.darts.backtest import is_leg_format
from scoracle.sports.darts.calibration import fit_scale_to_outcomes
from scoracle.sports.darts.elo import (
    EloConfig,
    EloRatings,
    Match,
    RatedMatch,
    expected_score,
    run_elo,
)
from scoracle.sports.darts.match import (
    MatchFormat,
    leg_probability_from_match,
    match_win_probability,
)
from scoracle.sports.darts.odds import blend, logistic, logit
from scoracle.sports.darts.walkforward import add_months, format_aware_probability

MODEL_VERSION = "darts-elo-v1.3.1"
OUTSIDER_GAP_FACTOR = 0.90  # model card, "What is not part of the model"
SCALE_FIT_MONTHS = 4  # same window as the rolling-origin evaluation


def fit_current_scale(history: Sequence[RatedMatch], months: int = SCALE_FIT_MONTHS) -> float:
    """Elo-to-leg conversion fitted on the last `months` of leg-format matches."""
    last_day = max(r.match.played_on for r in history)
    fit_from = add_months(last_day.replace(day=1), -(months - 1))
    recent = [r for r in history if r.match.played_on >= fit_from and is_leg_format(r.match)]
    return fit_scale_to_outcomes(
        recent, lambda r, scale: format_aware_probability(r.rating_gap, r.match, scale)
    )


@dataclass(frozen=True)
class Strengths:
    """Every player's strength on the forecast day."""

    elo: dict[str, float]  # Elo rating, including inactivity decay up to `on`
    scale: float  # Elo points per factor 10 in leg odds
    outsiders: frozenset[str]  # fewer than 30 tour-level matches
    on: date
    newcomer_elo: float  # rating used for a player with no matches in the data

    def elo_of(self, player: str) -> float:
        return self.elo.get(player, self.newcomer_elo)

    def leg_logit(self, player: str) -> float:
        """Strength such that P(A wins a leg against B) = logistic(strength_A - strength_B)."""
        return self.elo_of(player) * log(10) / self.scale

    def is_outsider(self, player: str) -> bool:
        return player in self.outsiders or player not in self.elo


def strengths_from_elo(elo: EloRatings, history: Sequence[RatedMatch], on: date) -> Strengths:
    return Strengths(
        elo={player: elo.rating(player, on=on) for player in elo.ratings},
        scale=fit_current_scale(history),
        outsiders=frozenset(p for p in elo.ratings if not elo.is_tour_player(p)),
        on=on,
        newcomer_elo=elo.inactivity_target(),
    )


def current_strengths(
    matches: Sequence[Match], on: date, config: EloConfig | None = None
) -> Strengths:
    """Run the Elo over all matches and return every player's strength on day `on`."""
    elo, history = run_elo(matches, config)
    return strengths_from_elo(elo, history, on)


@dataclass(frozen=True)
class MarketPrice:
    """The market's view of one known match: P(player_a wins), margin already removed."""

    player_a: str
    player_b: str
    p_a: float
    match_format: MatchFormat


@dataclass(frozen=True)
class MatchupModel:
    """P(A beats B) for any two players and any match format."""

    strengths: Strengths
    outsider_gap_factor: float = OUTSIDER_GAP_FACTOR
    # Shift in leg strength per player, learned from bookmaker odds (empty without odds).
    offsets: dict[str, float] = field(default_factory=dict)
    # Known matches with odds: pair -> (player, blended P(player wins)). Used as is.
    fixed: dict[frozenset[str], tuple[str, float]] = field(default_factory=dict)
    # The two parts of each blend, kept for the prediction log:
    # pair -> (player, model's P(player wins) before this price, market's P(player wins)).
    priced: dict[frozenset[str], tuple[str, float, float]] = field(default_factory=dict)

    def gap_factor(self, a: str, b: str) -> float:
        cross_pool = self.strengths.is_outsider(a) != self.strengths.is_outsider(b)
        return self.outsider_gap_factor if cross_pool else 1.0

    def leg_gap(self, a: str, b: str) -> float:
        """A's edge over B on the leg-logit scale, after recalibration and odds shifts."""
        raw = (
            self.strengths.leg_logit(a)
            + self.offsets.get(a, 0.0)
            - self.strengths.leg_logit(b)
            - self.offsets.get(b, 0.0)
        )
        return raw * self.gap_factor(a, b)

    def match_probability(self, a: str, b: str, match_format: MatchFormat) -> float:
        known = self.fixed.get(frozenset((a, b)))
        if known is not None:
            player, p = known
            return p if player == a else 1.0 - p
        return match_win_probability(logistic(self.leg_gap(a, b)), match_format)

    def blend_parts(self, a: str, b: str) -> tuple[float, float] | None:
        """For a priced match: (model's P(a wins) before the price, market's P(a wins)).
        None for a match without a price. The model part includes what the prices of
        earlier rounds taught about both players, but nothing from this match's own price."""
        known = self.priced.get(frozenset((a, b)))
        if known is None:
            return None
        player, p_model, p_market = known
        return (p_model, p_market) if player == a else (1.0 - p_model, 1.0 - p_market)

    def with_market(self, prices: Sequence[MarketPrice], market_weight: float) -> "MatchupModel":
        """A new model that has taken bookmaker prices into account.

        For each priced match:
        1. blend the model's probability with the market's (log-odds scale);
        2. use that blend directly for this match;
        3. work out which leg edge would produce the blended probability, and split the
           difference with the model's own edge evenly over both players. That shift
           carries the market's information into later rounds, where no odds exist yet.
        """
        offsets, fixed, priced = dict(self.offsets), dict(self.fixed), dict(self.priced)
        for price in prices:
            a, b = price.player_a, price.player_b
            p_model = self.match_probability(a, b, price.match_format)
            p_blend = blend(p_model, price.p_a, market_weight)
            fixed[frozenset((a, b))] = (a, p_blend)
            priced[frozenset((a, b))] = (a, p_model, price.p_a)
            implied_gap = logit(leg_probability_from_match(p_blend, price.match_format))
            shift = (implied_gap - self.leg_gap(a, b)) / self.gap_factor(a, b)
            offsets[a] = offsets.get(a, 0.0) + shift / 2
            offsets[b] = offsets.get(b, 0.0) - shift / 2
        return replace(self, offsets=offsets, fixed=fixed, priced=priced)


class LiveElo:
    """Ratings that keep learning inside one simulated tournament (experiment 014).

    The real pipeline updates the Elo with every real result, so by round 4 a qualifier on a
    run is rated higher than before the tournament. A simulation with fixed ratings ignores
    that. Here, after each simulated match, the winner gains what the Elo would give for a
    World Championship win: K (48; x 0.75 for players rated 2000+) x (1 - expected result).

    Simplifications: no margin of victory (simulated matches have no score; the multiplier
    is 1 on average) and only the winner is updated (the loser is out).
    """

    def __init__(
        self, model: MatchupModel, formats: Sequence[MatchFormat], config: EloConfig | None = None
    ) -> None:
        self.model = model
        self.formats = list(formats)
        self.config = config or EloConfig()
        self.elo_to_leg = log(10) / model.strengths.scale
        self.gained: dict[str, float] = {}  # Elo points won in this simulated tournament
        self._static_cache: dict[tuple[str, str, int], float] = {}
        self._moved_cache: dict[tuple[int, int], float] = {}

    def reset(self) -> None:
        self.gained = {}

    def probability(self, a: str, b: str, round_index: int) -> float:
        gained_a, gained_b = self.gained.get(a, 0.0), self.gained.get(b, 0.0)
        if not gained_a and not gained_b:  # nothing learned yet: the normal forecast
            key = (a, b, round_index)
            if key not in self._static_cache:
                self._static_cache[key] = self.model.match_probability(
                    a, b, self.formats[round_index]
                )
            return self._static_cache[key]
        shift = (gained_a - gained_b) * self.elo_to_leg * self.model.gap_factor(a, b)
        # Rounded to 0.002 on the leg-logit scale (0.05 points of leg chance), so the match
        # maths is done once per distinct gap instead of once per simulated match.
        step = round((self.model.leg_gap(a, b) + shift) * 500)
        if (step, round_index) not in self._moved_cache:
            self._moved_cache[(step, round_index)] = match_win_probability(
                logistic(step / 500), self.formats[round_index]
            )
        return self._moved_cache[(step, round_index)]

    def record(self, winner: str, loser: str) -> None:
        strengths = self.model.strengths
        winner_elo = strengths.elo_of(winner) + self.gained.get(winner, 0.0)
        loser_elo = strengths.elo_of(loser) + self.gained.get(loser, 0.0)
        k = self.config.k_major
        if self.config.elite_rating is not None and winner_elo >= self.config.elite_rating:
            k *= self.config.elite_k_multiplier
        self.gained[winner] = self.gained.get(winner, 0.0) + k * (
            1.0 - expected_score(winner_elo, loser_elo)
        )
