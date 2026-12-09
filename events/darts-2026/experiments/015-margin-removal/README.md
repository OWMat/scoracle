# 015: How should the bookmaker's margin be removed?

- **Sport / game:** darts, bookmaker odds in the forecast
- **Status:** promoted (by choice, on published evidence; see the decision)
- **Code:** [`015-margin-removal/run.py`](run.py)

## Hypothesis

Decimal odds $o_a$ and $o_b$ for the two players of a match give implied probabilities
$\pi_a = 1/o_a$ and $\pi_b = 1/o_b$ that sum to more than 1. The excess
$m = \pi_a + \pi_b - 1$ is the bookmaker's margin. The pipeline removed it by
normalisation, $p_a = \pi_a / (\pi_a + \pi_b)$, which takes the margin off both players in
proportion to their implied probability.

Bookmakers do not spread their margin that way. Bets on outsiders lose more per unit staked
than bets on favourites, the favourite–longshot bias, so an outsider's price contains a
larger share of the margin than normalisation removes. If that holds for darts, the
normalised probability of an outsider is too high. Outsiders sit in the low Scorito
categories, which pay the most points per win, and the captain is chosen by probability ×
points, so the error would fall where it costs most.

The alternatives:

- **Shin's method** (Shin 1992, 1993) derives the prices a bookmaker sets when a share $z$
  of the money comes from bettors who know the outcome. With $\Pi = \sum_i \pi_i$,

  $$
  p_i = \frac{\sqrt{z^2 + 4 (1 - z)\, \pi_i^2 / \Pi} - z}{2 (1 - z)} ,
  $$

  where $z$ is chosen so that the $p_i$ sum to 1 (Jullien and Salanié 1994). For two
  outcomes this is the same as taking half the margin off each player (Clarke, Kovalchik
  and Ingram 2017):

  $$
  p_a = \pi_a - \frac{m}{2} = \frac{1 + \pi_a - \pi_b}{2} .
  $$

- **The power method** (Clarke, Kovalchik and Ingram 2017): $p_i = \pi_i^k$, with $k$
  chosen so that the $p_i$ sum to 1.

## How I measured it

The project's rule is to keep a change only if it helps on an out-of-sample test chosen
beforehand. That test is not possible here: I have no darts odds with results. So the
question is split in two.

1. **Which method is more accurate** is taken from published comparisons on other sports,
   read before computing anything on my own prices.
2. **How much it matters for this forecast** is computed: the outsider's probability under
   each method on a grid of prices, the same after the blend with the model (market weight
   0.7), and on the 13 Grand Slam of Darts 2026 matches for which I had prices from
   Pinnacle, Unibet.nl and Toto.nl.

Decided beforehand: adopt a method other than normalisation only if (a) a peer-reviewed
comparison finds it more accurate than normalisation, (b) there is evidence of the
favourite–longshot bias in a two-player match market, and (c) the method gives a valid
probability for every price that can occur. The choice is then a judgement call, scored on
this tournament's own odds and results afterwards.

## Results

### Published evidence

| Source | Data | Finding |
|---|---|---|
| Štrumbelj (2014) | Several sports and bookmakers | Shin probabilities forecast better than normalised ones and than regression-based ones, across the bookmakers and sports examined; the advantage is smaller in larger markets |
| Štrumbelj (2016) | Comment on the same question | Normalisation gives biased probabilities; the differences between methods are large enough to change conclusions drawn from them |
| Clarke, Kovalchik and Ingram (2017) | Three bookmaker data sets, each a different sport | The power method beats normalisation in all three and beats or equals Shin's method; Shin's method and the additive method are the same for two competitors |
| Forrest and McHale (2007) | Men's professional tennis | Favourite–longshot bias throughout the range of odds |
| Lahvička (2014) | Almost 45,000 professional tennis matches | The bias is present, and much stronger in matches between lower-ranked players |

Limits of this evidence:

- I read the abstracts and the reference details of these papers, not the full texts, which
  are behind access restrictions. The findings above are the ones stated in the abstracts.
- None of it is on darts. I found no study of darts betting markets. Tennis is the closest
  analogue: a match between two players with one winner.
- Clarke, Kovalchik and Ingram (2017) appeared in a journal with a lower standing than the
  others. Its claim that Shin's method equals the additive method for two outcomes does not
  rest on the journal: the script solves Shin's general equation and compares it with the
  closed form, and the largest difference on the price grid is $2 \times 10^{-16}$.

### Size of the difference

Outsider's probability on a grid of prices:

| Favourite | Outsider | Margin | Normalised | Shin | Power |
|---|---|---|---|---|---|
| 1.80 | 2.05 | 4.3% | 46.8% | 46.6% | 46.5% |
| 1.54 | 2.48 | 5.3% | 38.3% | 37.7% | 37.4% |
| 1.22 | 4.07 | 6.5% | 23.1% | 21.3% | 20.2% |
| 1.08 | 8.00 | 5.1% | 11.9% | 10.0% | 8.7% |
| 1.04 | 11.0 | 5.2% | 8.6% | 6.5% | 4.8% |
| 1.02 | 15.0 | 4.7% | 6.4% | 4.3% | 2.6% |
| 1.01 | 21.0 | 3.8% | 4.6% | 2.9% | 1.4% |
| 1.005 | 26.0 | 3.3% | 3.7% | 2.2% | 0.7% |

After the blend with the model (market weight 0.7, model set equal to the normalised
price), the outsider's probability of winning the match changes by:

| Outsider, normalised | Outsider, Shin | Blend with normalised | Blend with Shin | Relative change |
|---|---|---|---|---|
| 38.3% | 37.7% | 38.3% | 37.9% | −1% |
| 23.1% | 21.3% | 23.1% | 21.8% | −5% |
| 11.9% | 10.0% | 11.9% | 10.5% | −12% |
| 8.6% | 6.5% | 8.6% | 7.1% | −18% |
| 4.6% | 2.9% | 4.6% | 3.3% | −28% |

On the 13 priced Grand Slam matches (median over two or three bookmakers), Shin's method
lowers the outsider's probability by 1.3 to 1.8 percentage points where the outsider is at
12% to 24% (5 matches), by 0.4 to 0.9 points at 33% to 43% (5 matches), and by 0.1 to 0.2
points in the three nearly even matches. The largest change is 12.3% → 10.6%.

A captain's value is probability × points × multiplier, so for an outsider the relative
change in the last column is also the relative change in their value as captain in that
round. Favourites move the other way by the same number of percentage points, which is a
small relative change for them (89.4% instead of 87.7%).

## Decision and lessons

**Shin's method replaces normalisation** in `implied_probability`
(`src/scoracle/sports/darts/odds.py`). The three conditions hold: (a) Štrumbelj (2014),
(b) Forrest and McHale (2007) and Lahvička (2014), (c) $(1 + \pi_a - \pi_b)/2$ lies
strictly between 0 and 1 for any pair of odds above 1.

Why not the power method, which the one direct comparison rates at least as high? At
extreme prices it moves much further (4.6% → 1.4% at 1.01 against 21), and there the
favourite's price is the least informative part of the pair: bookmakers rarely quote below
about 1.01, so the favourite's implied probability is capped by the price grid rather than
set by the market. Shin's method is the smaller of the two corrections, has the stronger
publication record, and needs no numerical solution for two outcomes.

This is a judgement call, not a result of my own test. It can be scored after the
tournament: `odds.csv` keeps the raw prices, so both conversions can be compared with the
results of the priced matches. One tournament is a small sample for that, in particular
for outsiders below 10%.

### Check on the real round 1 prices (4 December 2026)

The forecast run twice on the real draw, categories, points table and the odds of
4 December (Unibet.nl all 64 round 1 matches, Toto.nl 27; 100,000 simulations, the same
random numbers; [`real_draw.py`](real_draw.py)):

| | Shin's method | Normalisation |
|---|---|---|
| Team | — | the same, except the fourth E player |
| Fourth E player | Lukas Wenig, 96.2 expected points | Justin Hood, 93.8 |
| Round 1 captain | Lukas Wenig (91% to win) | Karel Sedláček (86%) |
| Team average | 3,233 | 3,208 |

Both differences come from one match: Wenig against Vicky Pruim, priced only by Unibet.nl
on 4 December, with Wenig a heavy favourite. At such a lopsided price the two methods differ
most (the grid above), so this is where the choice matters; Wenig's place and his captaincy rested on one bookmaker's
price for one match (Toto.nl priced it from 7 December). The other 19 picks do not depend on the
method.

Lesson: a step that looks like arithmetic ("divide by the sum") can carry a modelling
assumption, here that the margin is spread evenly over both players.

## References

- Clarke, S., Kovalchik, S., & Ingram, M. (2017). Adjusting bookmaker's odds to allow for
  overround. *American Journal of Sports Science*, 5(6), 45–49.
  [doi:10.11648/j.ajss.20170506.12](https://doi.org/10.11648/j.ajss.20170506.12)
- Forrest, D., & McHale, I. (2007). Anyone for tennis (betting)? *The European Journal of
  Finance*, 13(8), 751–768.
  [doi:10.1080/13518470701705736](https://doi.org/10.1080/13518470701705736)
- Jullien, B., & Salanié, B. (1994). Measuring the incidence of insider trading: A comment
  on Shin. *The Economic Journal*, 104(427), 1418–1419.
  [doi:10.2307/2235458](https://doi.org/10.2307/2235458)
- Lahvička, J. (2014). What causes the favourite-longshot bias? Further evidence from
  tennis. *Applied Economics Letters*, 21(2), 90–92.
  [doi:10.1080/13504851.2013.842628](https://doi.org/10.1080/13504851.2013.842628)
- Shin, H. S. (1992). Prices of state contingent claims with insider traders, and the
  favourite-longshot bias. *The Economic Journal*, 102(411), 426–435.
  [doi:10.2307/2234526](https://doi.org/10.2307/2234526)
- Shin, H. S. (1993). Measuring the incidence of insider trading in a market for
  state-contingent claims. *The Economic Journal*, 103(420), 1141–1153.
- Štrumbelj, E. (2014). On determining probability forecasts from betting odds.
  *International Journal of Forecasting*, 30(4), 934–943.
  [doi:10.1016/j.ijforecast.2014.02.008](https://doi.org/10.1016/j.ijforecast.2014.02.008)
- Štrumbelj, E. (2016). A comment on the bias of probabilities derived from betting odds
  and their use in measuring outcome uncertainty. *Journal of Sports Economics*, 17(1),
  12–26.
