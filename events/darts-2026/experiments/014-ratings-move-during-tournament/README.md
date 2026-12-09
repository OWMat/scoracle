# 014: Should ratings move inside a simulated tournament?

- **Sport / game:** darts, tournament simulation
- **Status:** promoted to the default simulation (by choice; see the decision)
- **Code:** [`014-ratings-move-during-tournament/run.py`](run.py)

## Hypothesis

The simulation uses each player's pre-tournament rating for all seven rounds. But during a
real tournament I learn: a qualifier who wins twice is probably better than I thought, and
my own pipeline will raise their rating between rounds. A simulation with fixed ratings
ignores that, so it should be too sure about favourites in the late rounds. Letting ratings
move after every *simulated* match ("hot" simulation, the approach FiveThirtyEight used for
its tournament forecasts) should give better late-round chances, and maybe different picks.

## How I measured it

1. **History.** For every major in the test period (Premier League left out: it's a league),
   take the matches where both players had already played in that tournament: 358 matches.
   Forecast them with ratings frozen at each player's first match of the tournament (×0),
   with the Elo's normal updates (×1), and with mixes in between and beyond.
2. **Effect.** Build the live simulation and compare its forecast, expected points and picks
   with the fixed-rating one (100,000 simulated tournaments, placeholder draw).

## Results

**History** (log loss on later-round matches; lower is better):

| | Matches | Frozen (×0) | ×0.5 | Updated (×1) | ×1.5 | ×2 |
|---|---|---|---|---|---|---|
| All majors | 358 | 0.5936 | 0.5909 | **0.5895** | 0.5896 | 0.5911 |
| World Championship 2025/26 | 62 | 0.5870 | 0.5831 | **0.5815** | 0.5825 | 0.5862 |
| Other majors | 296 | 0.5950 | 0.5925 | 0.5912 | **0.5910** | 0.5921 |
| First half of the test period | 265 | 0.5904 | 0.5869 | 0.5848 | **0.5843** | 0.5853 |
| Second half | 93 | 0.6028 | **0.6023** | 0.6028 | 0.6045 | 0.6074 |

Updating beats freezing by 0.004 per match, in 85% of bootstrap resamples. During a
tournament the rating gap between two players moves by 25 Elo points on average.

**Effect on the forecast:**

| | Fixed ratings | Live ratings |
|---|---|---|
| Luke Littler wins the title | 35.8% | 32.6% |
| Luke Humphries wins the title | 34.7% | 31.3% |
| Jonny Clayton wins the title | 1.6% | 2.3% |
| Round 4 winners from categories A–C (of 8) | 6.99 | 6.73 |
| Same team picks | – | 18–19 of 20, in all four points tables |
| What the fixed-rating team gives up | – | 0.03–0.16% of expected points |
| Time for 10,000 simulated tournaments | 1.2 s | 6.6 s |

## What it says

- **The idea is right, the size is small.** Updating is better in history, by about the
  amount the Elo itself was built to deliver, and the best mix is close to ×1: the Elo's own
  K is about right inside a tournament too. But 85% is short of proof.
- **It makes title chances more honest:** the two favourites lose about 3 points each to the
  rest of the field.
- **It doesn't change the picks.** Points shift a little from category A to D–F, but the
  order within each category hardly moves, and the team comes out the same.

## Decision and lessons

- **First verdict: park it.** The picks don't change, and fixed ratings allow the exact
  calculation, so chances and picks carry no simulation noise.
- **Revised the same day: adopted as the default.** The argument that settled it: running
  time is no constraint (ten minutes or an hour makes no difference here), so the only
  real cost, simulation noise, can be bought off with more simulations. At 100,000 a
  player's chance is accurate to about ±0.3 points. And the moving ratings describe what my
  own pipeline will really do between rounds. This is a **judgement call**: the historical
  evidence leans the right way (85%) without being proof.
- The default run is now 100,000 tournaments with moving ratings (about ten minutes).
  `--fixed-ratings` gives the old behaviour: exact, and done in half a minute.
- Known simplification: when choosing the captain inside a simulated tournament, the win
  chance still comes from the starting ratings.
- **Lesson, third time today:** the simulation is not where the points are. Three ideas to
  improve it (captain-aware picks, avoiding teammates, live ratings) each moved the result
  by a fraction of a percent. The inputs are what matter: the ratings of little-known
  qualifiers, and the odds.
