# World Championship forecast

Generated Dec 2026 by `scripts/darts/darts_forecast.py`. 100,000 simulated tournaments; ratings move during each simulated tournament, so a player on a run gets stronger ([experiment 014](../experiments/014-ratings-move-during-tournament/README.md)). With fixed ratings Luke Littler would win the title in 45.2% (exact calculation); here 42.7%.

| Input | Status |
|---|---|
| Ratings | darts-elo-v1.3.1, results up to 2026-11-30, rated on 2026-12-30 |
| Draw | real draw |
| Categories | Scorito |
| Points table | Scorito |
| Bookmaker odds | 121 matches priced, market weight 0.7 |
| Results entered | 114 matches |
| Team | entered (locked) |

## Title favourites

| Player | Cat | Elo | wins R1 | wins R2 | wins R3 | wins R4 | wins QF | wins SF | wins F |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Luke Littler | A | 2226 | 100% | 100% | 100% | 100% | 83% | 51% | 43% |
| Luke Humphries | A | 2249 | 100% | 100% | 100% | 83% | 70% | 38% | 31% |
| Ross Smith | B | 2089 | 100% | 100% | 100% | 61% | 40% | 34% | 10% |
| Gary Anderson | B | 2036 | 100% | 100% | 100% | 79% | 34% | 26% | 5.5% |
| Stephen Bunting | B | 1997 | 100% | 100% | 100% | 39% | 22% | 17% | 3.8% |
| Rob Cross | D | 2016 | 100% | 100% | 100% | 100% | 17% | 4.9% | 2.5% |
| Martin Schindler | C | 2066 | 100% | 100% | 100% | 76% | 18% | 3.9% | 2.0% |
| Jermaine Wattimena | C | 1953 | 100% | 100% | 100% | 17% | 9.4% | 2.1% | 1.1% |
| Ryan Joyce | D | 1925 | 100% | 100% | 100% | 61% | 39% | 10% | 1.0% |
| Alan Soutar | E | 1826 | 100% | 100% | 100% | 60% | 26% | 5.0% | 0.3% |
| Dave Chisnall | D | 1824 | 100% | 100% | 100% | 39% | 22% | 4.2% | 0.3% |
| Daryl Gurney | D | 1849 | 100% | 100% | 100% | 21% | 3.7% | 1.8% | 0.1% |

## Scorito team (points table: scorito)

| Cat | Player | World | Elo | wins R1 | wins R4 | Exp. points |
|---|---|---:|---:|---:|---:|---:|
| A | Luke Littler | 1 | 2226 | 100% | 100% | 230.9 |
| A | Luke Humphries | 4 | 2249 | 100% | 83% | 190.9 |
| A | Gerwyn Price | 3 | 2152 | 0.0% | 0.0% | 0.0 |
| B | Ross Smith | 7 | 2089 | 100% | 61% | 213.0 |
| B | Gary Anderson | 18 | 2036 | 100% | 79% | 197.8 |
| B | Nathan Aspinall | 9 | 2028 | 100% | 0.0% | 15.0 |
| C | Martin Schindler | 12 | 2066 | 100% | 76% | 223.9 |
| C | Danny Noppert | 15 | 1906 | 100% | 0.0% | 25.0 |
| C | Chris Dobey | 16 | 1926 | 0.0% | 0.0% | 0.0 |
| D | Niels Zonneveld | 26 | 1959 | 100% | 0.0% | 85.0 |
| D | Dirk van Duijvenbode | 23 | 1861 | 100% | 0.0% | 35.0 |
| D | Damon Heta | 22 | 1862 | 100% | 0.0% | 35.0 |
| E | Jeffrey de Graaf | 40 | 1855 | 100% | 0.0% | 50.0 |
| E | Karel Sedláček | 38 | 1846 | 100% | 0.0% | 50.0 |
| E | Lukas Wenig | 65 | 1698 | 100% | 0.0% | 50.0 |
| E | Kim Huybrechts | 44 | 1831 | 0.0% | 0.0% | 0.0 |
| F | Cam Crabtree | 67 | 1868 | 100% | 40% | 423.1 |
| F | Derek Coulson | 116 | 1714 | 0.0% | 0.0% | 0.0 |
| F | Daniel Klose | 135 | 1670 | 0.0% | 0.0% | 0.0 |
| F | Greg Ritchie | 100 | 1639 | 0.0% | 0.0% | 0.0 |

Team total over 100,000 simulated tournaments: **3186** on average (1825 from wins + 1361 from the captain); 10% of tournaments end below 2550, 10% above 3780.

## Captain

**Next round (R4), best captain first:**

| Player | Cat | Win chance | Expected points as captain |
|---|---|---:|---:|
| Martin Schindler | C | 76% | 229.4 |
| Cam Crabtree | F | 40% | 218.0 |
| Gary Anderson | B | 79% | 117.9 |
| Ross Smith | B | 61% | 91.1 |
| Luke Humphries | A | 83% | 87.2 |

**Later rounds (from the simulation):** who is most often the best captain, and what the captain adds on average.

| Round | Most likely captains | Avg. extra points |
|---|---|---:|
| R1 | Lukas Wenig (100%) | 100.0 |
| R2 | Jeffrey de Graaf (100%) | 0.0 |
| R3 | Cam Crabtree (100%) | 300.0 |
| R4 | Martin Schindler (100%) | 152.6 |
| QF | Ross Smith (48%), Gary Anderson (23%), Cam Crabtree (14%) | 187.3 |
| SF | Ross Smith (40%), Gary Anderson (34%), Luke Littler (22%) | 319.6 |
| F | Luke Littler (51%), Luke Humphries (38%), Ross Smith (4%) | 301.9 |

## What if a key player goes out?

Team average now: **3186** points (simulation noise about ±3).

The change counts everything: the player's own lost points, but also teammates in the same part of the bracket who now get an easier path. With low categories paying far more per win, it can even be positive.

| If this player loses their next match | Team average | Change | Most likely captains in that round |
|---|---:|---:|---|
| Cam Crabtree (F) | 3080 | -106 (-3%) | Martin Schindler (100%) |
| Luke Littler (A) | 3076 | -110 (-3%) | Ross Smith (48%), Gary Anderson (23%) |
| Martin Schindler (C) | 2918 | -268 (-8%) | Martin Schindler (100%) |

## Players without data

Not found in the match data; rated as a typical outsider: Kam Weng Cheng, Lihao Wen.
