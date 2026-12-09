# 005: Stage vs floor

- **Sport / game:** darts, majors + World Championship (main metric)
- **Status:** dropped in experiment 006 (first parked as inconclusive, with a sharper
  follow-up idea)
- **Code:** [`005-stage-vs-floor/run.py`](run.py)

## Hypothesis

Players Championship events are played on the "floor": rows of boards, hardly any crowd.
Majors, the World Championship, the European Tour and the World Series are played on stage,
in front of a crowd and TV cameras. Some players may handle that pressure better than
others. Tennis rating systems deal with a similar effect (surfaces) using separate ratings
per surface.

## Method

Every player keeps one overall Elo, plus a **stage offset** that starts at 0 and is learned
only from stage matches: `offset += k_stage × (result − expected)`. Stage matches are
forecast with overall Elo + offset; floor matches with overall Elo only. A newcomer doesn't
start at "1500 on stage", only at their normal level; the offset grows only with evidence.

## Results

| k_stage | Maj+WC (tuning) | All (tuning) | World Ch. (tuning) | Maj+WC (holdout) |
|---|---|---|---|---|
| 0 (baseline) | **0.6232** | 0.6253 | **0.567** | 0.6354 |
| 2 | 0.6233 | 0.6251 | 0.569 | |
| 4 | 0.6236 | 0.6250 | 0.571 | **0.6287** |
| 8 | 0.6246 | 0.6250 | 0.575 | |
| 16 | 0.6275 | 0.6254 | 0.582 | |

The tuning period shows **no gain** on the main metric (and the World Championship gets
slightly worse); the holdout shows a **clear gain**. These disagree.

**Honesty note:** k_stage = 4 was fixed in the script before running, so the holdout was also
shown for it. It wasn't used to choose, but I have now seen it, so this holdout can't serve
as a clean final check for stage ideas any more.

## What the offsets say

Biggest stage bonuses (players with 40+ stage matches): Joyce +45, Humphries +40,
Ratajski +35, Aspinall +35, Ross Smith +34, Littler +30. Biggest penalties: Cullen −26,
Sedláček −25, Dobey −20.

But the offsets **follow overall strength** (correlation 0.54):

| Overall Elo | < 1650 | 1650–1750 | 1750–1850 | > 1850 |
|---|---|---|---|---|
| Average stage offset | +0 | +8 | +15 | +31 |

So the offset mostly says "**top players beat their Elo on stage**", not "this player has a
stage personality". A likely explanation: stage matches are longer, and over longer matches
the better player wins more often than my conversion expects. That conversion is fitted
mostly on short floor matches.

## Decision and lessons

- **Parked, no change to the model.** The tuning period doesn't support it, and my rule is
  that the tuning period decides.
- **Follow-up idea (006):** one *global* adjustment for stage or long-format matches (e.g. a
  separate conversion scale), instead of a bonus per player. One number instead of dozens,
  so far less risk of fitting noise.
- **Methodology idea:** with a single tuning/holdout split, a result can depend on which
  months fall where. Evaluating on several consecutive time splits ("rolling-origin"
  evaluation) would make decisions like this one more robust.
- **Lesson:** an appealing story (some players thrive under pressure) can hide a simpler,
  structural effect (top players are underrated in long matches).
