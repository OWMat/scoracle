# 011: Is the inactivity decay too harsh?

- **Sport / game:** darts, majors + World Championship (main metric)
- **Status:** parked: no change for this World Championship; a gentler decay is the first
  candidate for v1.4 afterwards
- **Code:** [`011-inactivity-revisited/run.py`](run.py)

## Why

v1.3.1 pulls a rating towards the outsider level (1457) after 60 days without a match,
halving the distance every 180 days. A top player rated 2000 who misses eight months would
lose about 270 points. That feels harsh: a break costs sharpness, not half a career. And
I had already labelled keeping the decay a judgement call
([007](../007-pool-scales/README.md)): switched off, the model scored slightly better.

## What other rating systems do

| System | Inactivity | Variant tested here |
|---|---|---|
| Chess (FIDE) | Nothing: the rating waits, the player is only marked inactive | no decay |
| Glicko-2 (Lichess, Dota 2), TrueSkill (Xbox) | The rating stays, its *uncertainty* grows; the first games back move it faster | no decay + "comeback K" (own K × 1.5 or × 2 for the first 5–10 matches back) |
| Tennis Elo (Tennis Abstract) | A penalty after a long layoff, plus faster updates afterwards | decay + comeback K |
| NFL / NBA Elo (FiveThirtyEight) | A fixed share back to the mean between seasons, never more | capped decay: lose at most 25% or 50% of the distance |
| Ranked ladders in video games (League of Legends, Valorant) | Visible rank decays at the top tiers | not tested: that rule exists to keep people playing, it isn't a measurement of skill |
| My v1.3.1 | Open-ended decay towards the outsider level | baseline; also slower versions (half-life 365 / 730 days, grace 120 days) |

The Glicko idea is the most principled: not playing doesn't make a player worse by a known
amount, it makes the rating *less certain*. The comeback K is a simple way to get that inside an Elo.

## How I measured it

Decided before running:

1. Rolling origin over six quarters, main metric majors + World Championship, as always.
2. **Comeback calibration:** for players in their first match back after 90+ days, compare
   the predicted win chance with how often they won. All matches count (also minor events,
   where most comebacks happen), using the plain Elo expectation. The interesting group is
   **strong comebacks**: players who left with a rating of 1700 or more, selected once with
   the no-decay ratings so every variant is scored on the same 92 matches.
3. How many players in a World Championship-like field does the decay touch at all?

## Results

Rolling origin and comeback calibration (the two comeback K sizes scored almost the same; one shown):

| Variant | Maj+WC | Better in | All | Better in | Strong comebacks: predicted / won | Log loss there |
|---|---|---|---|---|---|---|
| **v1.3.1** (grace 60, half-life 180) | 0.6200 | – | 0.6235 | – | 54.4% / 55.4% | 0.579 |
| No decay (chess) | 0.6178 | 4/6 | 0.6229 | 3/6 | 70.6% / 55.4% | 0.623 |
| Half-life 365 | 0.6191 | 4/6 | 0.6228 | 4/6 | 61.2% / 55.4% | 0.579 |
| Half-life 730 | 0.6184 | 3/6 | 0.6226 | 4/6 | 65.5% / 55.4% | 0.591 |
| Grace 120, half-life 180 | 0.6192 | 3/6 | 0.6231 | 4/6 | 59.3% / 55.4% | 0.587 |
| Grace 120, half-life 365 | 0.6183 | 4/6 | 0.6227 | 4/6 | 64.3% / 55.4% | 0.590 |
| Capped: lose at most 25% | 0.6193 | 3/6 | 0.6226 | 5/6 | 62.2% / 55.4% | 0.580 |
| Capped: lose at most 50% | 0.6201 | 4/6 | 0.6233 | 4/6 | 56.7% / 55.4% | 0.573 |
| No decay + comeback K × 1.5 | 0.6179 | 4/6 | 0.6228 | 3/6 | 70.6% / 55.4% | 0.623 |
| v1.3.1 + comeback K × 1.5 | 0.6201 | 3/6 | 0.6234 | 3/6 | 54.3% / 55.4% | 0.580 |
| Half-life 365 + comeback K × 1.5 | 0.6193 | 4/6 | 0.6227 | 4/6 | 61.1% / 55.4% | 0.580 |

Strong comebacks split by the length of the break (opponent played in the last 30 days):

| Days away | Matches | Won | v1.3.1 predicted | No decay | Half-life 365 | Capped 25% |
|---|---|---|---|---|---|---|
| 30–60 (grace period, for reference) | 176 | 52.3% | 54.5% | 56.1% | 55.2% | 55.2% |
| 61–89 | 43 | 55.8% | 54.9% | 58.4% | 56.7% | 56.0% |
| 90–179 | 29 | 44.8% | 52.7% | 61.3% | 56.7% | 53.4% |
| 180+ | 48 | 64.6% | 54.4% | 74.8% | 62.8% | 66.2% |

Who the decay touches:

- Today, 108 of 390 established players lose 10+ points; the biggest are players who really
  have been away (Dom Taylor −264, Krčmar −183).
- In a World Championship-like field (top 128 of the Order of Merit, rated on 11 December)
  only **4 of 128** lose 10+ points, at most 43. Two of those are gaps in *my data* rather
  than in their calendar: results stop on 1 November, and Gary Anderson (−22) plays a
  limited schedule. The data refresh in early December removes most of this.

## What it says

- **Some decay is clearly right.** Without it, strong players coming back are predicted to
  win 71% and win 55%. The chess approach fails this test, and the comeback K doesn't repair
  it: the damage is in the first match back, before any faster learning can happen.
- **The hunch is right for long breaks.** After 180+ days, strong players won 65% of their
  first matches back where v1.3.1 gave them 54%. That is the open-ended half-life biting too
  hard. A slower decay (half-life 365) or a cap (lose at most 25%) lands at 63–66%.
- **For breaks up to six months, v1.3.1 is fine**, if anything still too kind (90–179 days).
- **Every gentler variant scores a little better overall**, by 0.001–0.002 on majors + World
  Championship, in 3 or 4 of 6 quarters. The last three model changes (007–009) were adopted at 5/6 or 6/6.
- All of this rests on small samples: 48 long comebacks means the 65% has a margin of about
  ±14 points.

## Decision and lessons

- **Parked, model stays v1.3.1.** The gain is below the bar this project set for itself
  (helps in most quarters, measurably), the comeback evidence is 48 matches, and for the
  World Championship it changes almost nothing: 4 of 128 players, 15 to 43 points each. The
  pre-registered unseen test (matches from 3 November) is defined on the frozen model, and
  changing it three weeks before the tournament for a 0.001 gain would trade a clean test
  for noise.
- **Candidate for v1.4 after the tournament:** half-life 365, or a cap at 25%. Both keep the
  good calibration for normal breaks and fix the long ones. The unseen November–January
  matches can then decide between them. (Judgement: of the two, the cap is closer to how
  the best-tested systems behave, a fixed step back and no further.)
- **Dropped: no decay, and the comeback K** in the forms tried. The Glicko idea is sound, but
  a K boost alone can't stand in for it.
- The new options (`inactivity_max_loss`, `return_boost_*` in `EloConfig`) are off by
  default, so v1.3.1 is unchanged.
- **Lesson:** "too harsh" and "too soft" were both true, for different lengths of break. One
  number (the overall log loss) would have hidden that; splitting the comebacks showed it.
