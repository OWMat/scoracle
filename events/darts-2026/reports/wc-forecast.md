# World Championship forecast

Generated Dec 2026 by `scripts/darts/darts_forecast.py`. 100,000 simulated tournaments; ratings move during each simulated tournament, so a player on a run gets stronger ([experiment 014](../experiments/014-ratings-move-during-tournament/README.md)). With fixed ratings Luke Littler would win the title in 41.9% (exact calculation); here 42.4%.

| Input | Status |
|---|---|
| Ratings | darts-elo-v1.3.1, results up to 2026-11-30, rated on 2026-12-31 |
| Draw | real draw |
| Categories | Scorito |
| Points table | Scorito |
| Bookmaker odds | 124 matches priced, market weight 0.7 |
| Results entered | 120 matches |
| Team | entered (locked) |

## Title favourites

| Player | Cat | Elo | wins R1 | wins R2 | wins R3 | wins R4 | wins QF | wins SF | wins F |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Luke Littler | A | 2226 | 100% | 100% | 100% | 100% | 83% | 50% | 42% |
| Luke Humphries | A | 2256 | 100% | 100% | 100% | 100% | 93% | 44% | 35% |
| Gary Anderson | B | 2051 | 100% | 100% | 100% | 100% | 53% | 43% | 11% |
| Ross Smith | B | 2102 | 100% | 100% | 100% | 100% | 47% | 38% | 8.1% |
| Rob Cross | D | 2016 | 100% | 100% | 100% | 100% | 17% | 4.8% | 2.5% |
| Ryan Joyce | D | 1935 | 100% | 100% | 100% | 100% | 54% | 11% | 0.8% |
| Alan Soutar | E | 1842 | 100% | 100% | 100% | 100% | 46% | 8.2% | 0.5% |
| Andrew Gilding | D | 1849 | 100% | 100% | 100% | 100% | 6.8% | 0.5% | 0.1% |
| Christian Kist | E | 1716 | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| Maik Kuivenhoven | E | 1827 | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| Adam Sevada | F | 1557 | 100% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| Joe Cullen | D | 1767 | 100% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |

## Scorito team (points table: scorito)

| Cat | Player | World | Elo | wins R1 | wins R4 | Exp. points |
|---|---|---:|---:|---:|---:|---:|
| A | Luke Littler | 1 | 2226 | 100% | 100% | 229.6 |
| A | Luke Humphries | 4 | 2256 | 100% | 100% | 219.5 |
| A | Gerwyn Price | 3 | 2152 | 0.0% | 0.0% | 0.0 |
| B | Gary Anderson | 18 | 2051 | 100% | 100% | 261.8 |
| B | Ross Smith | 7 | 2102 | 100% | 100% | 243.8 |
| B | Nathan Aspinall | 9 | 2028 | 100% | 0.0% | 15.0 |
| C | Martin Schindler | 12 | 2048 | 100% | 0.0% | 110.0 |
| C | Danny Noppert | 15 | 1906 | 100% | 0.0% | 25.0 |
| C | Chris Dobey | 16 | 1926 | 0.0% | 0.0% | 0.0 |
| D | Niels Zonneveld | 26 | 1959 | 100% | 0.0% | 85.0 |
| D | Dirk van Duijvenbode | 23 | 1861 | 100% | 0.0% | 35.0 |
| D | Damon Heta | 22 | 1862 | 100% | 0.0% | 35.0 |
| E | Jeffrey de Graaf | 40 | 1855 | 100% | 0.0% | 50.0 |
| E | Karel Sedláček | 38 | 1846 | 100% | 0.0% | 50.0 |
| E | Lukas Wenig | 65 | 1698 | 100% | 0.0% | 50.0 |
| E | Kim Huybrechts | 44 | 1831 | 0.0% | 0.0% | 0.0 |
| F | Cam Crabtree | 67 | 1851 | 100% | 0.0% | 325.0 |
| F | Derek Coulson | 116 | 1714 | 0.0% | 0.0% | 0.0 |
| F | Daniel Klose | 135 | 1670 | 0.0% | 0.0% | 0.0 |
| F | Greg Ritchie | 100 | 1639 | 0.0% | 0.0% | 0.0 |

Team total over 100,000 simulated tournaments: **2960** on average (1735 from wins + 1225 from the captain); 10% of tournaments end below 2400, 10% above 3300.

## Captain

**Next round (QF), best captain first:**

| Player | Cat | Win chance | Expected points as captain |
|---|---|---:|---:|
| Gary Anderson | B | 52% | 208.9 |
| Ross Smith | B | 48% | 191.1 |
| Luke Humphries | A | 93% | 186.5 |
| Luke Littler | A | 83% | 165.2 |

**Later rounds (from the simulation):** who is most often the best captain, and what the captain adds on average.

| Round | Most likely captains | Avg. extra points |
|---|---|---:|
| R1 | Lukas Wenig (100%) | 100.0 |
| R2 | Jeffrey de Graaf (100%) | 0.0 |
| R3 | Cam Crabtree (100%) | 300.0 |
| R4 | Martin Schindler (100%) | 0.0 |
| QF | Gary Anderson (100%) | 157.7 |
| SF | Gary Anderson (53%), Ross Smith (47%) | 365.2 |
| F | Luke Littler (50%), Luke Humphries (44%), Gary Anderson (2%) | 302.2 |

## What if a key player goes out?

Team average now: **2960** points (simulation noise about ±2).

The change counts everything: the player's own lost points, but also teammates in the same part of the bracket who now get an easier path. With low categories paying far more per win, it can even be positive.

| If this player loses their next match | Team average | Change | Most likely captains in that round |
|---|---:|---:|---|
| Gary Anderson (B) | 2798 | -162 (-5%) | Gary Anderson (100%) |
| Ross Smith (B) | 3106 | +146 (+5%) | Gary Anderson (100%) |
| Luke Littler (A) | 2854 | -105 (-4%) | Gary Anderson (100%) |

## Players without data

Not found in the match data; rated as a typical outsider: Kam Weng Cheng, Lihao Wen.
