# 009: A lower K for top players

- **Sport / game:** darts, majors + World Championship (main metric)
- **Status:** promoted → **model v1.3**
- **Code:** [`009-elite-k/run.py`](run.py)

## Why

In v1.2 Luke Humphries (2251) was rated above Luke Littler (2221), although Littler won
79–84% of his matches for two years and the last two World Championships. The cause:
Littler lost four matches in six weeks (Clayton, Woodhouse, Crabtree, Ratajski). For a player
expected to win 91% of the time, every loss costs a lot, so he dropped 108 points.

Elo mainly reflects the last ~20 matches. For a player far above the rest, one bad month
then weighs very heavily. Chess handles this explicitly: FIDE uses a lower K for top-rated
players, so a few results move them less.

## Method

Each player's own K is multiplied by a factor once their rating passes a threshold (2000 is
roughly the top 10). Other players are unaffected. Also measured: log loss on the 402 test
matches with a top-5% player.

## Results (rolling origin, six quarters, vs v1.2)

| Variant | Maj+WC | Better in | All | Better in | Top-player matches | Littler | Humphries |
|---|---|---|---|---|---|---|---|
| v1.2 | 0.6223 | – | 0.6238 | – | 0.5382 | 2221 | 2251 |
| ≥ 2100, K × 0.75 | 0.6200 | 5/6 | 0.6237 | 4/6 | 0.5368 | 2247 | 2238 |
| ≥ 2100, K × 0.5 | 0.6194 | 3/6 | 0.6239 | 3/6 | 0.5365 | 2264 | 2216 |
| **≥ 2000, K × 0.75** | **0.6200** | **5/6** | **0.6235** | **5/6** | **0.5353** | **2243** | **2235** |
| ≥ 2000, K × 0.5 | 0.6185 | 4/6 | 0.6232 | 4/6 | 0.5339 | 2255 | 2209 |

Bootstrap on the full test period (2,000 resamples): v1.3 vs v1.2 on Majors + WC +0.0012,
95% interval −0.0005 to +0.0030, better in 91% of resamples.

## Decision and lessons

- **Promoted: rating ≥ 2000 → K × 0.75.** The most consistent variant (5 of 6 quarters on
  both measures) and the most moderate. K × 0.5 was 0.0015 better on average but less
  consistent.
- **The gain in accuracy is small** and not statistically certain (91%). The main benefit is
  stability: top players no longer lose their place after one bad month. Littler is #1
  again.
- **Lesson:** a face-validity check ("Littler below Humphries can't be right") pointed to a
  known Elo weakness, and a fix from chess turned out to help, if modestly.
