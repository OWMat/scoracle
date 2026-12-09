# 008: Margin of victory

- **Sport / game:** darts, majors + World Championship (main metric)
- **Status:** promoted → **model v1.2**
- **Code:** [`008-margin-of-victory/run.py`](run.py)

## Question

Until now a 6-0 and a 6-5 counted the same. Football and NFL Elo let the margin count. For
darts there are arguments both ways: a 6-5 often hinges on one missed double (noise), but a
pro beating an amateur 6-0 says more than "won".

## Method

The margin only changes how much ratings *move*; forecasts are still "who wins", so there's no
look-ahead. As in NFL Elo:

- `margin = (winner legs − loser legs) / winner legs`: 6-0 → 1.0, 6-3 → 0.5, 6-5 → 0.17.
- K is multiplied by `1 + weight × (margin − 0.5)`, so an average win keeps the normal K.
- A **brake for favourites** (NFL Elo's "autocorrelation correction"): the bigger the
  favourite, the less extra credit for a big win, so top players can't inflate their rating
  by crushing weak opponents, as they're expected to.

## Results (rolling origin, six quarters, vs v1.1)

| Weight | Maj+WC | Better in | All | Better in |
|---|---|---|---|---|
| 0 (v1.1) | 0.6271 | – | 0.6260 | – |
| 0.5 | 0.6250 | 6/6 | 0.6250 | 6/6 |
| 1.0 | 0.6234 | 6/6 | 0.6242 | 6/6 |
| **1.5** | **0.6223** | **6/6** | **0.6238** | **5/6** |
| 2.0 | 0.6217 | | 0.6238 | |
| 3.0 | 0.6218 | | 0.6245 | |

## Decision and lessons

- **Promoted: weight 1.5.** A 6-0 moves ratings 1.75× as much as a normal win, a 6-5 half as
  much. 2.0 was 0.0006 better on the main metric, which is noise; 1.5 is the most moderate
  setting that captures nearly all of the gain.
- One of the clearest wins of all experiments: better in every quarter, for every strength
  tried.
- Ricky Evans moves up further (#98 → #85 among players with 30+ matches).
- **Lesson:** the worry was that darts margins are mostly noise. Over thousands of matches the
  signal wins: how convincingly someone wins does say something about their level.
