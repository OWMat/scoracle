# 010: One more year of history

- **Sport / game:** darts, majors + World Championship (main metric)
- **Status:** dropped; model stays v1.3.1
- **Code:** [`010-longer-history/run.py`](run.py)

## Question

The model uses results from November 2024. Experiment 003 found that more history didn't
help, but that was before the batch-fit starting ratings (007). A longer batch fit sees more
matches between tour pros and amateurs, so it might set their "exchange rate" more reliably.

## Data

One extra year downloaded: November 2023 – October 2024, 14,985 matches (256 API calls).
Cleaned data from November 2023: 46,437 matches (vs 31,484 from November 2024).

To keep the frozen model unchanged, the data window is now an explicit setting
(`HISTORY_FROM = 2024-11-01` in `backtest.py`), applied before removing duplicates. v1.3.1
reproduces exactly with the extra year in the database.

## Variants

- **A:** batch fit over 16 months (Nov 2023 – Feb 2025), then Elo.
- **B:** batch fit over Nov 2023 – Feb 2024, then a year of extra Elo updates.
- **C:** batch fit over 12 months (Nov 2023 – Oct 2024), then Elo.

## Results

Rolling origin (six quarters, mean log loss):

| Variant | Maj+WC | Better in | All | Better in | Tour player vs outsider: predicted / won |
|---|---|---|---|---|---|
| v1.3.1 | 0.6200 | – | 0.6235 | – | 69.9% / 65.7% |
| A | 0.6182 | 4/6 | 0.6267 | 0/6 | 79.9% / 66.2% |
| B | 0.6171 | 3/6 | 0.6231 | 3/6 | 71.8% / 66.2% |
| C | 0.6164 | 5/6 | 0.6241 | 3/6 | 75.1% / 66.2% |

Full test period, bootstrap (1,000 resamples) vs v1.3.1:

| Variant | Maj+WC gain | Better in | All gain | Better in | World Championship only |
|---|---|---|---|---|---|
| B | +0.0014 | 79% | +0.0000 | 51% | 0.5896 (v1.3.1: 0.5864) |
| C | −0.0021 | 26% | −0.0025 | 1% | 0.6060 (v1.3.1: 0.5864) |

## Decision and lessons

- **Dropped.** No variant improves robustly. C looked best in the rolling-origin average but
  is worse on the full test period and clearly worse on the World Championship itself.
- **Why:** a longer batch fit pushes tour pros further above outsiders than results justify
  (up to 80% predicted vs 66% won). That's exactly World Championship round 1: pros against
  qualifiers.
- The extra year stays in the database but isn't used. The data window is now explicit, so
  adding data can never silently change the frozen model.
- **Lesson:** two independent checks (rolling origin and the full-period bootstrap) can
  disagree; a change has to pass both, and a calibration check on the matches that matter
  most (pros vs qualifiers) can reveal what an average hides.
