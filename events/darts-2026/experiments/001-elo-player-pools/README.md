# 001: Elo and separate player pools

- **Sport / game:** darts, World Championship backtest (2025/26)
- **Status:** promoted

## Hypothesis

The first backtest was overconfident (favourites given 96% won only 74%), and the Elo top 3
contained Beau Greaves and Fallon Sherrock above Humphries. Women's Series matches form a
separate pool: winning there inflates Elo without saying much about strength against the
main tour. Leaving that pool out should improve the forecasts.

## How I measured it

Backtest on all 127 matches of the 2025/26 World Championship, with Elo trained only on
matches before 11 Dec 2025. Metric: log loss (lower is better; coin flip = 0.693).

## Result

| Training data | Fitted scale | Log loss (Elo + set format, frozen) | Favourite won |
|---|---|---|---|
| All PDC tiers | 857 | 0.709 | 64.6% |
| **Without Women's Series** | 1012 | **0.597** | **67.7%** |
| Also without WDF/other/regional | 1017 | 0.598 | 67.7% |

## Decision and lessons

- **Promoted:** `womens_series` is excluded by default (`EXCLUDED_TIERS` in
  `sports/darts/backtest.py`).
- Removing the small WDF/other pools made no difference, so they stay in.
- **Caution:** 127 matches is a small test set. Differences of ~0.005 log loss are noise.
  I should be careful not to tune many choices on this one tournament (that would overfit
  the test set). A second test tournament (e.g. 2024/25, with older training data) would help.
- Still open: plain Elo (0.589) is slightly *better* than Elo + set format (0.597), so the
  model is still a bit overconfident in long matches. Likely cause: rating uncertainty gets
  amplified over long formats. Candidate for experiment 002.
- Smaller pool effects remain (e.g. a #143-ranked player in my Elo top 10).
