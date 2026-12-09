# 002: Elo settings and the overconfidence in long matches

- **Sport / game:** darts, all tour-level matches
- **Status:** promoted (partly). Re-run after the same-day leak fix (experiment 003): scores moved ≤ 0.0006, conclusions unchanged
- **Code:** [`002-elo-settings/run.py`](run.py)

## Hypotheses

1. Qualifiers and minor events (often against amateurs) inflate ratings; a lower K for
   them should help. (A #143-ranked player was in my Elo top 10.)
2. Newcomers start at 1500 even when they come from amateur qualifiers; a lower start
   (decided at their first match, so no look-ahead) should help.
3. New players need to be able to rise quickly: a higher K for their first 20 matches.
4. The model is overconfident in long matches (Elo + format worse than plain Elo). Shrinking
   rating gaps for players with few matches should fix that.

## How I measured it

**Walk-forward evaluation** (new): every match is forecast with the ratings from just before
it, then the result is applied. Scored on all tour-level matches (Players Championship,
European Tour, World Series, majors, World Championship), log loss of "Elo + format".

- **Tuning period:** 1 Jul 2025 – 30 Apr 2026 (4,894 matches): settings compared here.
- **Holdout:** 1 May – 2 Nov 2026 (3,132 matches): looked at once, at the end.

## Results (tuning period, one change at a time)

| Change | All | Majors | World Ch. |
|---|---|---|---|
| Baseline (K 32/24/24) | 0.6332 | 0.653 | 0.596 |
| Minor K 12 | 0.6299 | 0.649 | 0.584 |
| **Minor K 8** | **0.6288** | 0.647 | 0.579 |
| Start minor 1400 | 0.6329 | 0.651 | 0.606 |
| Start minor 1300 | 0.6315 | 0.647 | 0.623 |
| **Provisional (first 20 matches K×2)** | **0.6305** | 0.649 | 0.587 |
| Shrink c=10 / 25 / 50 | 0.634 / 0.635 / 0.638 | | |

The shrink made things worse, so the overconfidence did **not** come from inexperienced
players. New hypothesis 5: my leg model assumes every leg is an independent coin toss, but
real matches vary more (form on the day, nerves, throw). So long matches are less
predictable than the pure maths says. Fix: fit the Elo-to-leg conversion **on match
results** (what I forecast) instead of on exact leg scores.

| Combination | Conversion fitted on | All | Majors | World Ch. |
|---|---|---|---|---|
| Baseline | leg scores | 0.6332 | 0.653 | 0.596 |
| Minor K 8 + provisional | leg scores | 0.6263 | 0.644 | 0.572 |
| **Minor K 8 + provisional** | **match results** | **0.6258** | **0.643** | **0.571** |

## Holdout check (never used for choosing)

| | All | Players Ch. | European Tour | Majors |
|---|---|---|---|---|
| Baseline | 0.6369 | 0.634 | 0.663 | 0.658 |
| **Chosen** | **0.6293** | 0.628 | 0.648 | 0.642 |

The improvement holds on unseen data.

## Decision and lessons

- **Promoted:** K 8 for minor events, provisional K (first 20 matches ×2), conversion fitted
  on match results. Now the defaults in `EloConfig` and `walk_forward`.
- **Not promoted:** lower starting values (they hurt World Championship forecasts, where
  many qualifiers come from minor events) and the uncertainty shrink.
- "Elo + format" is now as good as plain Elo: the overconfidence is gone.
- Krčmar moved from #10 to #22; the top 12 are all established top players.
- **Lesson:** an idea that sounds right (shrink for uncertainty) can fail the test. The
  real cause was the model's independence assumption, found by fitting to what I actually
  predict.
- **Lesson:** a holdout period keeps the comparison honest when comparing many settings.
