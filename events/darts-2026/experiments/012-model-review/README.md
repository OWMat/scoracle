# 012: Is the Elo sound? A review of v1.3.1

- **Sport / game:** darts, all tour-level matches and majors + World Championship
- **Status:** recorded: the model is sound and good enough for a first tournament; two
  small weak spots noted for v1.4
- **Code:** [`012-model-review/run.py`](run.py)

## Why

Experiments 001–011 each asked "does this change help?". None asked the broader question:
with everything added up, does the model behave the way a rating model should? This is a
review of the frozen model, not a new variant.

## Checks (decided before running)

On the walk-forward test period (July 2025 – November 2026, 8,029 matches):

1. **Calibration:** when the model says X%, does the favourite win X% of the time?
2. **Sharpness:** would multiplying every forecast's log-odds by one factor have scored
   better? Below 1 means the model is too sure of itself, above 1 too careful.
3. **Match length:** the same, split by short and long matches. My match maths treats every
   leg as an independent draw; if that's wrong, long matches show it first.
4. **Form:** does a player who has been beating expectations over the last 10 matches keep
   doing so? If Elo used results efficiently, recent form would add nothing.

## Results

**Calibration, all tour-level matches:**

| Model says | Matches | Predicted | Favourite won |
|---|---|---|---|
| 50–55% | 1,437 | 52.6% | 53.2% |
| 55–60% | 1,493 | 57.5% | 58.7% |
| 60–70% | 2,592 | 64.7% | 64.6% |
| 70–80% | 1,657 | 74.4% | 73.7% |
| 80–90% | 709 | 83.9% | 83.2% |
| 90–100% | 141 | 93.0% | 92.2% |

Within a percentage point everywhere. On the 887 majors + World Championship matches the
bands jump around more (69% won where 74% was predicted, 98% where 94% was), without a
direction: that is what 45–265 matches per band look like.

**Sharpness:** the best factor is 0.97 on all matches and 0.93 on majors + World
Championship, for a log loss gain of 0.0000 and 0.0004. Nothing to win.

**Match length:**

| Format | Matches | Predicted | Favourite won | Best factor |
|---|---|---|---|---|
| First to 6 legs or fewer | 7,456 | 65.2% | 65.5% | 0.98 |
| First to 7–9 legs | 229 | 62.7% | 60.7% | 0.82 |
| First to 10+ legs | 217 | 68.4% | 68.7% | 1.11 |
| World Championship (sets) | 127 | 75.0% | 70.1% | 0.70 |

**Form** (7,832 tour-level matches, split by how different the two players'
recent form was):

| Form difference | Matches | In-form player: predicted | Won |
|---|---|---|---|
| Small | 2,610 | 50.1% | 50.5% |
| Medium | 2,610 | 47.5% | 49.9% |
| Large | 2,612 | 44.6% | 46.3% |

## What it says

- **The core is sound.** Calibration is close to perfect on 8,000 matches and no global
  correction would improve it. For a model with about six settings, that is the main thing.
- **Weak spot 1: the World Championship itself.** Favourites were given 75% and won 70%, on
  one edition (127 matches; the margin on that 70% is about ±8 points, so this may be one
  upset-heavy year). The other long formats show no consistent pattern, which argues against a
  general "long matches are less predictable" flaw. Two things already lean against it: the
  pro-vs-outsider factor of 0.90, and bookmaker odds, which carry 70% of the weight for
  every match they price.
- **Weak spot 2: a little form is left on the table.** The player in better recent form wins
  about 2 points more often than the ratings say. Small but consistent in both larger
  groups. A higher K was tested and rejected in [003](../003-recency-history-wc-weight/README.md), so
  the fix would be a separate short-term form term, not a faster Elo.

## Decision and lessons

- **No change. v1.3.1 is good enough for this tournament.** Neither weak spot is worth
  reopening a frozen model for: the first rests on one tournament, the second is worth
  roughly 2 points of win probability in a third of matches, and bookmaker odds contain both
  (the market sees form, and prices World Championship upsets better than my model does).
- **Easy improvements, in order of expected value, for v1.4 after the tournament:**
  1. A short-term form term (this experiment).
  2. A gentler decay for long breaks ([011](../011-inactivity-revisited/README.md)).
  3. Re-check World Championship overconfidence with two editions instead of one.
- **Where the real gains are** is outside the Elo: bookmaker odds now, and three-dart
  averages (paid data) later. Win/loss ratings with six settings are close to what this data
  can give.
- **Lesson:** a model can be well calibrated on average and still off in the one place that
  matters most. Checking the target event separately is worth a table.
