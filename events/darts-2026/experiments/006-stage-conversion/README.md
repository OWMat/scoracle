# 006: Rolling-origin evaluation, a stage conversion, and a data error

- **Sport / game:** darts, majors + World Championship (main metric)
- **Status:** dropped (stage conversion, stage offsets); promoted (rolling-origin evaluation,
  two data fixes)
- **Code:** [`006-stage-conversion/run.py`](run.py)

## Why

Experiment 005 ended with the tuning period and the holdout disagreeing. One tuning period
and one holdout are like judging a student on a single exam. So:

1. **Rolling-origin evaluation:** cut the test period into consecutive quarters. Each quarter
   may only learn from what came before it (ratings from all earlier matches, the conversion
   from the four months before it). An improvement must show up in most quarters, not once.
2. **Stage conversion:** 005 suggested top players beat their Elo on stage. Instead of a
   bonus per player, learn one separate Elo-to-leg conversion for stage matches.

## A data error found along the way

The first run showed **zero** majors in April–June 2026, when the Premier League and UK Open
are played. Two problems:

- My "Majors" evaluation group used the data's **tier labels**, which are inconsistent (the
  Premier League is often labelled `tour_other`). The Elo already identified majors by
  competition id. **359 major matches** were missing from the main metric. Fixed: the group
  now uses competition ids too.
- Competition `cp_BFTQZQ`, listed by DartsAPI among the PDC majors as "World Masters",
  holds the **amateur WDF World Masters** (October 2025, 83 matches between amateurs). The
  Elo had been giving those matches major weight (K 48). Fixed: removed from the majors.

Numbers in experiments 001–005 were computed before these fixes; re-running their scripts
now gives slightly different values.

## Results (after the fixes), change vs current model per quarter

| Quarter | n Maj+WC | Stage conversion Δ | Stage offsets (005) Δ |
|---|---|---|---|
| Jul–Sep 2025 | 71 | +0.0041 | −0.0017 |
| Oct–Dec 2025 | 285 | +0.0035 | −0.0001 |
| Jan–Mar 2026 | 384 | +0.0004 | +0.0012 |
| Apr–Jun 2026 | 59 | −0.0102 | +0.0114 |
| Jul–Sep 2026 | 68 | −0.0085 | −0.0065 |
| Oct–Nov 2026 | 32 | +0.0021 | −0.0061 |
| **Better in** | | **2/6** | 4/6 (mean −0.0003) |

Negative = better. The fitted conversions even point the *other* way: on stage, favourites
win slightly fewer legs than on the floor (scale 1401 vs 1208).

## Re-check of earlier decisions with rolling origin

Removing each adopted setting from the current model:

| Setting removed | Maj+WC change | Worse in | Verdict |
|---|---|---|---|
| K 8 for minor events | +0.0059 | 6/6 | robust |
| Inactivity decay | +0.0009 | 6/6 | robust (small) |
| Major K 48 (back to 32) | +0.0035 | 3/6 | helps on average, not consistently |
| Provisional K | −0.0006 | 3/6 | neutral |

## Decision and lessons

- **Dropped:** separate stage conversion; per-player stage offsets (005). Neither holds up
  across quarters. 005's convincing holdout result was one lucky period.
- **Kept:** all current settings. Major K 48 and provisional K are marked as weaker
  evidence. Provisional K stays by choice: it doesn't hurt, and it lets new talent rise fast.
- **Promoted:** rolling-origin evaluation as the standard test from now on.
- **Lesson:** a single holdout can mislead; six consecutive quarters are much harder to
  fool.
- **Lesson:** look at the data behind a surprising number. "Zero majors in spring" uncovered
  a broken metric and an amateur tournament treated as a major.
