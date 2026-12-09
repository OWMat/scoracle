# 007: Putting amateur pools and the tour on one scale

- **Sport / game:** darts, majors + World Championship (main metric)
- **Status:** promoted (batch-fit starting ratings) → **model v1.1**
- **Code:** [`007-pool-scales/run.py`](run.py)

## The problem

Comparing my Elo with the Order of Merit showed Ricky Evans (world #52) at #284 and Peter
Wright (world #35) at #281 among players with 30+ matches. Elo works like a closed economy of
points: everyone starts at 1500, and points only move between players who meet. Tour players
mostly play each other, regional amateurs mostly play each other, and the few matches between
the groups (qualifiers, with a low K) teach Elo almost nothing about how the groups compare.
So a slightly losing tour pro (Evans, 94-109) ended up level with amateurs on 1500.

It mattered for forecasts: in matches between a tour player and an outsider, v1 gave the tour
player 59.6% on average; they won 65.7%. That's World Championship round 1 territory.

The literature knows this problem: rating pools that rarely meet drift apart (e.g. regional
youth chess pools), and batch models such as Bradley-Terry need connected pools to put players
on one scale.

## Ideas tested (rolling origin, six quarters)

- **A.** Newcomers entering via minor events start lower (1400 / 1300).
- **B.** Minor-event matches between a tour player and an outsider count fully (cross-pool K).
- **C.** **Batch-fit starting ratings:** fit all matches of the warm-up period (Nov 2024 –
  Feb 2025, never evaluated) at once with Bradley-Terry, which uses every link between the
  pools. Elo takes over from 1 March 2025. Players who appear later start at the typical
  outsider rating from that fit (1457).

## Results

| Variant | Maj+WC | Better in | All | Tour player: predicted / won | Evans | White |
|---|---|---|---|---|---|---|
| v1 | 0.6352 | – | 0.6282 | 59.6% / 65.7% | #284 | #336 |
| A: start 1300 | 0.6379 | 3/6 | 0.6318 | 56.3% / 65.7% | #341 | #359 |
| B: cross-pool K 24 | 0.6366 | 1/6 | 0.6282 | 60.3% / 65.7% | #268 | #321 |
| **C: batch seed** | **0.6272** | **5/6** | **0.6259** | **68.7% / 65.7%** | **#100** | **#107** |
| C + B (K 24) | 0.6283 | 5/6 | 0.6259 | 68.3% / 65.7% | #100 | #104 |

**Why A failed:** my data starts on 1 November 2024 with qualifiers, so many pros (Evans,
Wright) also had a qualifier as their "first match" and were wrongly started low.

## Follow-up: inactivity decay after seeding

Decay pulled inactive ratings towards 1500, but after seeding 1500 is no longer "average", so
inactive amateurs drifted *up*. Options:

| | Maj+WC vs decay to 1500 | Krčmar | Evans |
|---|---|---|---|
| Decay off | −0.0029 (better in 4/6) | #38 | #149 |
| **Decay towards outsider level (1457)** | −0.0002 | **#124** | **#98** |

**Judgement call:** decay towards the outsider level. Switching it off
scores slightly better, but players returning after a long break are rare in the test data
(71 matches), while every World Championship has a few. Krčmar, inactive since March, back at
#38 isn't credible.

## Decision and lessons

- **Promoted:** batch-fit starting ratings (`seed_until`), inactivity decay towards the
  outsider level. Model **v1.1**: Maj+WC 0.6352 → 0.6271, All 0.6282 → 0.6260 (six-quarter
  means).
- **Dropped:** A (lower start by first match) and B (cross-pool K).
- **Lesson:** a ranking comparison exposed a weakness the metric hid. A sanity check against
  an outside reference is worth doing.
- **Lesson:** where the data window starts can create artefacts ("first match" was a qualifier
  for almost everyone).
