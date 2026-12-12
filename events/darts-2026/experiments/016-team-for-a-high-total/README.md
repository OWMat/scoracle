# 016: Should the team aim for a high total instead of the highest average?

- **Sport / game:** darts, Scorito team choice
- **Status:** one swap (Kevin Doets for Ross Smith) promoted for the team entered on
  10 December 2026 and reversed on 11 December 2026, before the first match, after failing
  its re-test on the deadline-day odds; two rejected after a test of each swap on its own
- **Code:** [`016-team-for-a-high-total/run.py`](run.py)

## Hypothesis

The pipeline picks the team with the highest expected points. Scorito ranks a team against
tens of thousands of others, and a place near the top of that ranking needs a total far
above the average, not a high average. A team chosen for its upper tail (a high quantile of
the simulated team total) may differ from the expected-points team, cost a little on the
average and gain in the tail. The question for this tournament is how much the picks change,
and what that costs and gains; it informs the team rule of later events and does not change
the team for this one.

Teammates who can meet each other lower the spread of the total (one of the two is sure to
go through), so a tail-seeking team may avoid such pairs; outsiders with a small chance of a
deep run (category F pays 75 to 180 points per win) may enter.

## How I measure it (fixed before the run)

1. **Inputs:** those of the forecast of 9 December 2026: the real draw, Scorito's points
   table and categories, the odds of 9 December, ratings that move during each simulated
   tournament. The starting team is that forecast's team (by expected points).
2. **Candidates:** per category, the players picked plus the next 8 by expected points.
3. **Search:** a hill climb as in [013](../013-captain-aware-team/README.md): keep making the
   single best swap within a category while the objective goes up, on 20,000 simulated
   tournaments (seed 1), the captain chosen per round by the pipeline's rule. Three
   objectives: the mean team total, its 90th percentile ($q_{0.90}$) and its 99th
   percentile ($q_{0.99}$).
4. **Check:** every resulting team and the starting team on 50,000 fresh simulated
   tournaments (seed 99) that the search never saw: mean, $q_{0.90}$, $q_{0.99}$, and
   $\Pr(\text{total} \geq t)$ with $t$ the starting team's $q_{0.99}$ on the same
   tournaments. Uncertainty of the differences from 200 paired bootstrap resamples (95%
   interval).
5. **Reading:** a tail team counts as better in the tail only if its gain in $q_{0.99}$ (or
   $q_{0.90}$) on the fresh tournaments has a bootstrap interval above zero.

The proxy has limits fixed in advance too: a quantile of my own total says nothing about
what other teams pick. A high place needs a high total *and* points others do not have, so
without Scorito's pick percentages this measures only the first half.

## Results

Differences with the starting team are on the 50,000 fresh tournaments, with 95% paired
bootstrap intervals in brackets. Team totals are multiples of 5, so the quantiles move in
steps of 5.

### The searches

Starting team on the inputs of 9 December: mean 3274, $q_{0.90}$ 4200, $q_{0.99}$ 4885.
On the inputs of 10 December (November results complete, 27 more matches; odds of that
day): mean 3266, $q_{0.90}$ 4205, $q_{0.99}$ 4875. Same code and seeds on both days.

The swaps the searches return: **a** Doets for Ross Smith (B), **b** Searle for Noppert
(C), **c** Searle for Dobey (C), **d** De Decker for Wenig (E).

| Inputs | Search on | Swaps | Mean | 90th pct. | 99th pct. |
|---|---|---|---:|---:|---:|
| 9 Dec | mean | a, c | +6 (+2 to +10) | +35 (+25 to +45) | +45 (+25 to +65) |
| 9 Dec | 90th pct. | a, b, d | +1 (−5 to +4) | +45 (+35 to +55) | +55 (+35 to +75) |
| 9 Dec | 99th pct. | a, c, d | +5 (+1 to +9) | +45 (+35 to +55) | +55 (+30 to +75) |
| 10 Dec | mean | a, c | +8 (+4 to +13) | +35 (+25 to +45) | +40 (+20 to +55) |
| 10 Dec | 90th pct. | a, b, d | 0 (−5 to +4) | +45 (+35 to +55) | +55 (+35 to +75) |
| 10 Dec | 99th pct. | a, d | 0 (−3 to +4) | +25 (+20 to +35) | +50 (+35 to +65) |

A total at or above the starting team's $q_{0.99}$ occurs in 1.0% of the tournaments for
the starting team and in 1.2% to 1.3% for the searched teams (intervals +0.1 to +0.4
percentage points). The search on $q_{0.90}$ returns the same three swaps on both days;
swap a appears in every search, swap d in every search on the tail. The search on
$q_{0.99}$ is the least stable (its objective rests on the top 200 of 20,000
tournaments).

### The players swapped

Inputs of 10 December: the probability of winning a match in each round and the player's
expected points.

| | Player | Cat. | Round 1 | R1 | R2 | R3 | R4 | Points | Teammates |
|---|---|---|---|---:|---:|---:|---:|---:|---:|
| out | Ross Smith | B | Rodriguez | 90% | 82% | 51% | 32% | 99.0 | 3, from R3 |
| in | Kevin Doets | B | Herberg | 96% | 83% | 58% | 21% | 92.7 | 2, from R3 |
| out | Danny Noppert | C | Hall | 91% | 61% | 28% | 14% | 88.5 | 1, from R3 |
| in | Ryan Searle | C | Sykes | 56% | 38% | 29% | 15% | 80.2 | 2, from R2 |
| out | Lukas Wenig | E | Pruim | 90% | 36% | 13% | 4% | 93.0 | 3, from R3 |
| in | Mike De Decker | E | Kumar | 82% | 38% | 11% | 5% | 90.8 | 2, from R4 |

*Teammates* counts the team players each can meet by round 4, and the earliest round. Ross
Smith can meet Zonneveld (round 3), Van Duijvenbode and Wenig (round 4); Doets Dobey (3)
and Littler (4); Noppert Gary Anderson (3); Searle Crabtree (2) and Price (4); Wenig Van
Duijvenbode (3), Zonneveld and Ross Smith (4); De Decker Heta and Ritchie (4).

Each player swapped in has fewer expected points of his own than the one he replaces. The
starting team had four players in one section of 16 (Zonneveld, Van Duijvenbode, Ross
Smith, Wenig), at most one of whom can reach the quarter-final; the three swaps leave two
there. The team after the swaps still has pairs: Searle can meet Crabtree in round 2,
Doets can meet Dobey in round 3.

### The package of three swaps

The whole distribution of the team total (inputs of 10 December), captain included:

| Team | Mean | SD | 1st pct. | 10th | 25th | Median | 75th | 90th | 99th |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Starting team | 3266 | 728 | 1530 | 2330 | 2780 | 3270 | 3770 | 4205 | 4875 |
| Three swaps | 3266 | 753 | 1505 | 2310 | 2745 | 3260 | 3795 | 4250 | 4930 |

Tournament by tournament the package scores more than the starting team in 43.6%, the same
in 1.9% and less in 54.5%; the median difference is −35 points, and 90% of the differences
lie between −755 and +1,000. At the same mean, it trades a slightly lower total in ordinary
tournaments for a higher one in good tournaments. Without Wenig, the round 1 captain would
be Sedláček (captain value 133.4 against Wenig's 134.7).

Its risks, as read before the test below: more spread rather than more points; Searle's
round 1 (no points in 44% of tournaments, against 9% for Noppert); gains of about 1.5%
measured inside the frozen model's own simulation, which has known errors (title chances
against the outright market; the regional qualifiers, among them De Decker's opponent Nitin
Kumar, whose data is incomplete); and no information on what other teams pick.

### Each swap on its own

Added after the package results above, because Searle for Noppert replaces a player with a
91% chance in round 1 by one with 56%. The table is therefore a diagnosis of the package,
not a fresh search; `run.py` now reports it with every run. Inputs of 10 December; the
last column is the share of tournaments in which the team scores more, and less, than the
starting team.

| Team | Mean | 10th pct. | 90th pct. | 99th pct. | Better / worse |
|---|---:|---:|---:|---:|---|
| Starting team | 3266 | 2330 | 4205 | 4875 | |
| Doets for Ross Smith | +3 (0 to +6) | −5 (−10 to +5) | +15 (+10 to +25) | +35 (+25 to +45) | 44% / 39% |
| Searle for Noppert | 0 (−3 to +3) | −20 (−30 to −10) | +15 (+5 to +25) | +10 (−5 to +25) | 27% / 58% |
| De Decker for Wenig | −3 (−4 to −1) | −15 (−20 to −5) | +5 (+5 to +15) | +30 (+15 to +40) | 34% / 41% |
| Doets and De Decker | 0 (−3 to +4) | −10 (−20 to +5) | +25 (+20 to +35) | +50 (+35 to +65) | 45% / 49% |
| Doets and Searle | +2 (−2 to +6) | −15 (−25 to 0) | +30 (+25 to +40) | +40 (+25 to +60) | 41% / 54% |
| All three | 0 (−5 to +4) | −20 (−30 to −10) | +45 (+35 to +55) | +55 (+35 to +75) | 44% / 55% |

- **Doets for Ross Smith** costs nothing measurable (mean and $q_{0.10}$ unchanged within
  their intervals), gains in the tail, and scores more than the starting team in more
  tournaments than it scores less. It also makes sense without the simulation: Doets has
  the higher chance in round 1 (96% against 90%), and Ross Smith was one of the four team
  players in one section of 16.
- **Searle for Noppert** lowers the bad tournaments ($q_{0.10}$ −20, interval below zero)
  without a measurable gain at $q_{0.99}$, and scores less than the starting team in 58% of
  the tournaments. Most of the package's gain comes from the other two swaps.
- **De Decker for Wenig** exchanges a little of the mean and of $q_{0.10}$ for a higher
  $q_{0.99}$.

### Confirmation of the one swap kept

The swap was chosen after looking at the same 50,000 tournaments that measured it, so it
was tested once more on tournaments never used for a choice: 100,000 with a new seed
(2027), inputs of 10 December, `run.py --confirm "Kevin Doets" "Ross Smith"`. The rule was
fixed before the run: keep Doets only if the 95% intervals of the difference in the mean
and at $q_{0.90}$ both lie above zero; otherwise Ross Smith, the expected-points pick, stays.

| | With Ross Smith | With Doets | Difference |
|---|---:|---:|---:|
| Mean | 3262.6 | 3266.4 | +3.8 (+1.5 to +5.8) |
| 10th pct. | 2325 | 2335 | +10 (+5 to +20) |
| Median | 3270 | 3265 | −5 (−10 to 0) |
| 90th pct. | 4200 | 4220 | +20 (+15 to +25) |
| 99th pct. | 4900 | 4925 | +25 (+10 to +35) |

With Doets the team scores more in 43.8% of the tournaments, the same in 17.5% and less in
38.8%. Both conditions hold, so the swap stays. The gain is about 0.1% of the mean, and it
is a gain inside the model: whether the model rates Doets and Ross Smith correctly is not
something its own simulation can test.

### Re-test on the deadline-day odds

The same test, with the same seed and the same rule, on the odds of 11 December 2026
(14:28 CET), the deadline-day fetch. The two later fetches before the first match (15:59
and 17:24) moved no team player's price by 2 points or more, and the test was not repeated
on them:

| | With Ross Smith | With Doets | Difference |
|---|---:|---:|---:|
| Mean | 3266.9 | 3268.4 | +1.4 (−0.8 to +3.4) |
| 10th pct. | 2330 | 2340 | +10 (0 to +15) |
| Median | 3275 | 3265 | −10 (−15 to −5) |
| 90th pct. | 4205 | 4225 | +20 (+15 to +25) |
| 99th pct. | 4895 | 4920 | +25 (+15 to +35) |

With Doets the team scores more in 43.7% of the tournaments, the same in 17.6% and less in
38.7%. The interval of the mean difference contains zero, so the swap fails the rule and
Ross Smith returns to the team.

The prices of 11 December differ little from those of 10 December (1 of the 128 match
prices moved by 2 percentage points or more), yet the estimated mean difference fell from
+3.8 to +1.4. A small change in the match probabilities changes the outcome of every
simulated match drawn close to its threshold, and through the bracket the outcomes of
later rounds, so the two runs behave as partly independent samples. A difference of about
two points in a total near 3,270 is at the resolution of a test on 100,000 tournaments.

## Decision and lessons

- **Reversed on 11 December 2026, before the first match: the team is the
  expected-points team.** Doets for Ross Smith failed the re-test on the deadline-day odds (mean
  +1.4, −0.8 to +3.4); by the rule fixed in advance, the expected-points pick stays. The
  round 1 captain is Wenig in both teams.
- **Promoted for the team entered on 10 December 2026 (judgement call): only Ross Smith →
  Kevin Doets.** It is the one swap without a measurable cost, it beats the start
  head-to-head, it can be explained without the model, and it passed a confirmation test
  fixed in advance on 100,000 new tournaments (mean +3.8, +1.5 to +5.8). Wenig stays in the team and is
  the round 1 captain. Searle and De Decker are rejected: the first costs in bad
  tournaments, the second only exchanges average for tail.
- **The tail gain of the package is real but small:** about +45 points at $q_{0.90}$ and
  +55 at $q_{0.99}$ (1% of the total). The search on the mean gains 6 points (+1.9 to
  +9.9), where [013](../013-captain-aware-team/README.md) measured −0.3 ± 5.8 on the real
  draw with fixed ratings and 4,000 search tournaments. The two agree within 013's
  interval; with moving ratings and five times as many tournaments the captain effect of
  013 becomes measurable.
- **Expected points per player are not the whole story:** they ignore the captain, and the
  captain values a team spread over the bracket. The cost of teammates in the same section
  is small (a few points on 3,266), but it is not zero.
- **For the next event:** search on simulated totals (captain included), then test every
  swap the search proposes on its own, and keep only swaps that cost nothing measurable in
  the ordinary tournaments; report the tail next to the mean.
- **Lesson:** a package of swaps can hide a swap that hurts. The search returned three swaps
  together, and the package looked better in the tail at no cost on the average; one of the
  three, which also made no sense on its own (a 56% player for a 91% one), made the bad
  tournaments worse. Testing each change of a package separately, and distrusting a change
  that cannot be explained without the model, caught it.
