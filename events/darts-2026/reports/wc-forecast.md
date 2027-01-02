# World Championship forecast

Generated Jan 2027 by `scripts/darts/darts_forecast.py`. 100,000 simulated tournaments; ratings move during each simulated tournament, so a player on a run gets stronger ([experiment 014](../experiments/014-ratings-move-during-tournament/README.md)). With fixed ratings Luke Littler would win the title in 58.0% (exact calculation); here 58.6%.

| Input | Status |
|---|---|
| Ratings | darts-elo-v1.3.1, results up to 2026-11-30, rated on 2027-01-02 |
| Draw | real draw |
| Categories | Scorito |
| Points table | Scorito |
| Bookmaker odds | 126 matches priced, market weight 0.7 |
| Results entered | 124 matches |
| Team | entered (locked) |

## Title favourites

| Player | Cat | Elo | wins R1 | wins R2 | wins R3 | wins R4 | wins QF | wins SF | wins F |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Luke Littler | A | 2232 | 100% | 100% | 100% | 100% | 100% | 67% | 59% |
| Luke Humphries | A | 2260 | 100% | 100% | 100% | 100% | 100% | 33% | 25% |
| Ross Smith | B | 2119 | 100% | 100% | 100% | 100% | 100% | 81% | 15% |
| Ryan Joyce | D | 1960 | 100% | 100% | 100% | 100% | 100% | 19% | 0.8% |
| Christian Kist | E | 1716 | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| Maik Kuivenhoven | E | 1827 | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| Adam Sevada | F | 1557 | 100% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| Joe Cullen | D | 1767 | 100% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| Tommy Morris | E | 1950 | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| Scott Williams | E | 1893 | 100% | 100% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| Jeffrey de Zwaan | F | 1718 | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| Chris Dobey | C | 1926 | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |

## Scorito team (points table: scorito)

| Cat | Player | World | Elo | wins R1 | wins R4 | Exp. points |
|---|---|---:|---:|---:|---:|---:|
| A | Luke Littler | 1 | 2232 | 100% | 100% | 274.8 |
| A | Luke Humphries | 4 | 2260 | 100% | 100% | 200.3 |
| A | Gerwyn Price | 3 | 2152 | 0.0% | 0.0% | 0.0 |
| B | Ross Smith | 7 | 2119 | 100% | 100% | 373.8 |
| B | Gary Anderson | 18 | 2034 | 100% | 100% | 125.0 |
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

Team total over 100,000 simulated tournaments: **2834** on average (1754 from wins + 1080 from the captain); 10% of tournaments end below 2400, 10% above 3000.

## Captain

**Next round (SF), best captain first:**

| Player | Cat | Win chance | Expected points as captain |
|---|---|---:|---:|
| Ross Smith | B | 81% | 484.9 |
| Luke Littler | A | 67% | 266.0 |
| Luke Humphries | A | 33% | 134.0 |

**Later rounds (from the simulation):** who is most often the best captain, and what the captain adds on average.

| Round | Most likely captains | Avg. extra points |
|---|---|---:|
| R1 | Lukas Wenig (100%) | 100.0 |
| R2 | Jeffrey de Graaf (100%) | 0.0 |
| R3 | Cam Crabtree (100%) | 300.0 |
| R4 | Martin Schindler (100%) | 0.0 |
| QF | Gary Anderson (100%) | 0.0 |
| SF | Ross Smith (100%) | 364.6 |
| F | Luke Littler (67%), Luke Humphries (33%) | 315.1 |

## What if a key player goes out?

Team average now: **2834** points (simulation noise about ±2).

The change counts everything: the player's own lost points, but also teammates in the same part of the bracket who now get an easier path. With low categories paying far more per win, it can even be positive.

| If this player loses their next match | Team average | Change | Most likely captains in that round |
|---|---:|---:|---|
| Ross Smith (B) | 2377 | -456 (-16%) | Ross Smith (100%) |
| Luke Littler (A) | 2808 | -25 (-1%) | Ross Smith (100%) |
| Luke Humphries (A) | 2847 | +13 (+0%) | Ross Smith (100%) |

## Players without data

Not found in the match data; rated as a typical outsider: Kam Weng Cheng, Lihao Wen.
