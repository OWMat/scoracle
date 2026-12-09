"""Walk-forward evaluation: predict every match using only what was known before it.

Elo is naturally "online": for each match we first read both ratings (the forecast), then
apply the result. Walking through all matches in date order therefore gives an honest
forecast for every match. We score the forecasts in a test window, grouped by type of event,
and fit the Elo-to-leg conversion only on data *before* that window.

Compared with a single-tournament backtest, this scores thousands of matches instead of
~127, so differences between model versions are much less likely to be luck.
"""

from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal

from scoracle.sports.darts.backtest import WORLD_CHAMPIONSHIP_SETS, is_leg_format
from scoracle.sports.darts.calibration import (
    ForecastScore,
    fit_scale,
    fit_scale_to_outcomes,
    leg_probability,
    score_forecasts,
)
from scoracle.sports.darts.elo import (
    WORLD_CHAMPIONSHIP_ID,
    EloConfig,
    Match,
    RatedMatch,
    expected_score,
    match_level,
    run_elo,
)
from scoracle.sports.darts.match import MatchFormat, match_win_probability, race_win_probability
from scoracle.sports.darts.stage import is_stage, stage_adjusted_gaps

# Which matches we care about predicting well, and how we group them in the report.
EVALUATION_GROUPS: dict[str, Callable[[Match], bool]] = {
    "World Championship": lambda m: (
        m.competition_id == WORLD_CHAMPIONSHIP_ID and match_level(m) == "major"
    ),
    # By competition id, like the Elo itself: the tier labels in the data are inconsistent
    # (e.g. the Premier League is often labelled "tour_other").
    "Majors": lambda m: match_level(m) == "major",
    "Players Championship": lambda m: m.tier == "players_championship",
    "European Tour": lambda m: m.tier == "european_tour",
    "World Series": lambda m: m.tier == "world_series",
}


# Main metric (decision 2026-11-09): the events closest to the World Championship.
MAIN_METRIC = "Majors + WC"
# The validation (model card, website, experiments) ends on the last day of data the model
# was frozen on. Matches downloaded later update the ratings but are not scored, so every
# published number keeps reproducing. It is the default end of `walk_forward`.
VALIDATION_TEST_TO = date(2026, 11, 1)
# Extra group: matches where at least one player returns after a long break.
RETURNING = "Returning after break"
RETURNING_AFTER_DAYS = 90


def evaluation_group(match: Match) -> str | None:
    for name, belongs in EVALUATION_GROUPS.items():
        if belongs(match):
            return name
    return None


def format_aware_probability(gap: float, match: Match, scale: float) -> float | None:
    """P(winner wins) for this match's format, or None if the format is unknown.

    World Championship: sets per round. Leg-format events: a race to the winner's leg count
    (in a first-to-N match the winner always ends on N legs).
    """
    p_leg = leg_probability(gap, scale)
    if match.competition_id == WORLD_CHAMPIONSHIP_ID:
        sets = WORLD_CHAMPIONSHIP_SETS.get(match.round or "")
        return match_win_probability(p_leg, MatchFormat(sets_to_win=sets)) if sets else None
    if is_leg_format(match):
        return race_win_probability(p_leg, match.winner_score)
    return None


@dataclass(frozen=True)
class Prediction:
    rated: RatedMatch
    group: str
    p_model: float  # Elo + format, P(actual winner wins)
    p_plain: float  # plain Elo expected score, ignores format


@dataclass(frozen=True)
class WalkForwardResult:
    scale: float
    n_scale_matches: int
    predictions: list[Prediction]
    stage_scale: float | None = None  # set when stage matches get their own conversion

    def scores(self) -> dict[str, dict[str, ForecastScore]]:
        """Scores per evaluation group (plus 'All') and per model."""
        by_group: dict[str, list[Prediction]] = defaultdict(list)
        for p in self.predictions:
            by_group[p.group].append(p)
            by_group["All"].append(p)
            if p.group in ("Majors", "World Championship"):
                by_group[MAIN_METRIC].append(p)
            days_off = [d for d in (p.rated.winner_days_off, p.rated.loser_days_off) if d]
            if days_off and max(days_off) >= RETURNING_AFTER_DAYS:
                by_group[RETURNING].append(p)
        return {
            group: {
                "coin flip": score_forecasts([0.5] * len(preds)),
                "plain Elo": score_forecasts([p.p_plain for p in preds]),
                "Elo + format": score_forecasts([p.p_model for p in preds]),
            }
            for group, preds in by_group.items()
        }


def shrink_factor(rated: RatedMatch, uncertainty_matches: float) -> float:
    """How much to trust a rating gap, given the experience of the less experienced player.

    With n matches behind them, we keep n / (n + c) of the gap. c = 0 means full trust.
    A newcomer's gap is shrunk towards "even", so forecasts aren't extreme about players we
    know little about. Their rating itself is untouched, so a talent can still rise fast.
    """
    if uncertainty_matches <= 0:
        return 1.0
    n = min(rated.winner_matches, rated.loser_matches)
    return n / (n + uncertainty_matches)


def walk_forward(
    matches: Sequence[Match],
    config: EloConfig | None = None,
    scale_fit_from: date = date(2025, 3, 1),
    test_from: date = date(2025, 7, 1),
    test_to: date | None = VALIDATION_TEST_TO,
    uncertainty_matches: float = 0.0,
    fit_to: Literal["scores", "outcomes"] = "outcomes",  # experiment 002
    k_stage: float = 0.0,  # stage offset learning rate; 0 = off (experiment 005)
    separate_stage_scale: bool = False,  # own conversion for stage matches (experiment 006)
) -> WalkForwardResult:
    """Run Elo over all matches once, fit the conversion before `test_from`, score after it.

    Matches before `scale_fit_from` are warm-up: ratings are still settling from the shared
    starting value, so they're used to build ratings but not to fit or test anything.
    The test ends on `test_to` (default: the day the model was frozen on); None = no end.
    """
    _, history = run_elo(matches, config)
    gaps = stage_adjusted_gaps(history, k_stage)
    scale_matches = [
        (r, gap)
        for r, gap in zip(history, gaps, strict=True)
        if scale_fit_from <= r.match.played_on < test_from and is_leg_format(r.match)
    ]

    def fit(pairs: list[tuple[RatedMatch, float]]) -> float:
        if fit_to == "outcomes":
            return fit_scale_to_outcomes(
                pairs, lambda rg, s: format_aware_probability(rg[1], rg[0].match, s)
            )
        return fit_scale([r for r, _ in pairs])

    if separate_stage_scale:
        scale = fit([(r, g) for r, g in scale_matches if not is_stage(r.match)])
        stage_scale = fit([(r, g) for r, g in scale_matches if is_stage(r.match)])
    else:
        scale = fit(scale_matches)
        stage_scale = None

    predictions = []
    for rated, adjusted_gap in zip(history, gaps, strict=True):
        day = rated.match.played_on
        if day < test_from or (test_to and day > test_to):
            continue
        group = evaluation_group(rated.match)
        gap = adjusted_gap * shrink_factor(rated, uncertainty_matches)
        match_scale = stage_scale if stage_scale and is_stage(rated.match) else scale
        p_model = format_aware_probability(gap, rated.match, match_scale)
        if group is None or p_model is None:
            continue
        p_plain = expected_score(rated.winner_rating, rated.loser_rating)
        predictions.append(Prediction(rated, group, p_model, p_plain))
    return WalkForwardResult(scale, len(scale_matches), predictions, stage_scale)


@dataclass(frozen=True)
class Fold:
    """One "exam": fit the conversion on `fit_from`..`test_from`, test on the fold itself."""

    name: str
    fit_from: date
    test_from: date
    test_to: date


def add_months(day: date, months: int) -> date:
    month_index = day.month - 1 + months
    return date(day.year + month_index // 12, month_index % 12 + 1, 1)


def quarterly_folds(
    start: date = date(2025, 7, 1), end: date = date(2026, 11, 2), fit_months: int = 4
) -> list[Fold]:
    """Consecutive three-month test windows. Each fold may only learn from what came before
    it: ratings from all earlier matches, the conversion from the `fit_months` before it."""
    folds = []
    test_from = start
    while test_from <= end:
        next_start = add_months(test_from, 3)
        test_to = min(date.fromordinal(next_start.toordinal() - 1), end)
        name = f"{test_from:%b %Y}-{test_to:%b %Y}"
        folds.append(Fold(name, add_months(test_from, -fit_months), test_from, test_to))
        test_from = next_start
    return folds


def rolling_origin(
    matches: Sequence[Match], folds: Sequence[Fold], config: EloConfig | None = None, **options
) -> list[tuple[Fold, dict[str, dict[str, ForecastScore]]]]:
    """Walk-forward scores per fold, so a change has to prove itself in several periods."""
    return [
        (
            fold,
            walk_forward(
                matches,
                config,
                scale_fit_from=fold.fit_from,
                test_from=fold.test_from,
                test_to=fold.test_to,
                **options,
            ).scores(),
        )
        for fold in folds
    ]
