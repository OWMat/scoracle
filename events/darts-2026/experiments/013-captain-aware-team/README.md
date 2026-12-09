# 013: Choosing the team with the captain in mind

- **Sport / game:** Scorito WK Darts, team selection
- **Status:** parked: no measurable gain on the placeholder draw, nor on the real draw (4 Dec 2026)
- **Code:** [`013-captain-aware-team/run.py`](run.py)

## Hypothesis

The pipeline picks, per category, the players with the highest expected points. Two things
could make that less than the best team:

1. **The captain.** A quarter to a half of all points come from the captain, and only one
   player per round can be captain. Three category F players who are all good captain
   options in round 1 are worth less together than their separate numbers suggest.
2. **Teammates meeting each other.** If two of my players are drawn to meet, only one can
   go through.

## How I measured it

A hill climb starts from the pipeline's team and keeps making the best single swap within a
category (candidates: the next five players per category) as long as the simulated team
total, **captain included**, goes up. The search uses 4,000 simulated tournaments. The
result is then scored against the original team on 10,000 *fresh* tournaments, because a
search always finds "improvements" in the simulations it searched on.

## Result

Placeholder draw, four candidate points tables:

| Points table | Team by expected points | Gain in the search | Gain on fresh simulations | Swaps |
|---|---|---|---|---|
| flat | 1,599 | +2.8 | −0.8 ± 3.7 | 3 |
| rising | 1,692 | +8.4 | +4.6 ± 3.9 | 2 |
| steep | 3,755 | +0.1 | −2.2 ± 4.5 | 1 |
| compressed | 1,048 | +1.4 | +0.8 ± 1.5 | 2 |

At best +0.3% of the team total, and indistinguishable from zero in three of four tables.

Real draw, Scorito's categories and points table, the odds of 4 December 2026 (same search
and check settings, exact chances with fixed ratings):

| Points table | Team by expected points | Gain in the search | Gain on fresh simulations | Swaps |
|---|---|---|---|---|
| Scorito | 3,276 | +9.0 | −0.3 ± 5.8 | 1 (Luke Woodhouse → Ryan Searle) |

The one swap the search found does not hold on fresh simulations: no gain.

## What it says

- **Teammates meeting each other costs nothing in expected points.** A player's expected
  points already include everyone in their path, teammates too. If Beau Greaves is likely to
  run into Luke Humphries, the number for Greaves is already low because of it; picking both doesn't
  lose anything twice. What matters is *who a player meets*, whoever owns them.
- **The captain doesn't change the picks either.** The likely reason: the players with the
  highest expected points are also the best captain options, so picking by expected points
  already serves the captain.
- Meeting teammates does change the **spread**: two of ours in one match is one guaranteed
  win, so the team total becomes a little more predictable. That only matters if I ever
  play for a rank in a league instead of for the most points.

## Decision and lessons

- **Parked:** the pipeline keeps picking by expected points. Simple, exact, and as good as
  the search within the noise.
- **Repeated on the real draw:** no gain there either (−0.3 ± 5.8 on 3,276), so the team
  stays chosen by expected points.
- The helper functions (`summarise_path`, `improve_team`) stay in the code, tested, for a game in which they could matter.
- **Lesson:** the obvious improvement was already priced in. The value of the simulation is
  less in picking differently than in knowing what the picks are worth and who to captain.
