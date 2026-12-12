# Darts model card (v1.3.1)

One page that summarises the Scoracle darts rating model: what it does, how it was built,
how good it is, and where it can go wrong. The step-by-step explanation is on the
website's method pages. A number in brackets after a choice is the experiment that tested it ([all experiments](../experiments/README.md)).

## What it does

It rates every darts player with an Elo number and turns two ratings into the probability of
winning a match in a given format (for example first to 7 sets in the World Championship
final). Those probabilities feed the simulation of the tournament and, from there, the
Scorito team.

## How a rating is built

1. **Data:** PDC results from 1 November 2024 onwards (DartsAPI): about 31,500 matches
   between 4,800 players after cleaning. Duplicate matches are removed, amateur WDF events
   count as minor, and the Women's Series is left out.
2. **Starting ratings:** the first four months (November 2024 to February 2025) are fitted
   in one go with a Bradley-Terry model, which puts tour players and regional amateurs on
   one scale ([007](../experiments/007-pool-scales/README.md)). Players who appear later start at
   the typical outsider level, 1457.
3. **Updates:** after every match both ratings move by `K × (result − expected result)`.
   - K: 48 for majors and the World Championship, 24 for tour events, 8 for qualifiers and
     minor events ([002](../experiments/002-elo-settings/README.md),
     [004](../experiments/004-inactivity-opponents-majors/README.md)).
   - Players rated 2000 or more (roughly the top 10) use K × 0.75, as FIDE does in chess,
     so one bad month does not knock them down ([009](../experiments/009-elite-k/README.md)).
   - Margin of victory: a 6-0 moves ratings 1.75 times as much as an ordinary win, a 6-5
     half as much, with a damping factor for big favourites
     ([008](../experiments/008-margin-of-victory/README.md)).
   - Matches are processed by date and, within a day, by round and match id, so no forecast
     sees a later result and every run gives identical ratings.
4. **Inactivity:** after 60 days without a match, a rating drifts towards the outsider level,
   halving the distance every 180 days ([004](../experiments/004-inactivity-opponents-majors/README.md),
   [007](../experiments/007-pool-scales/README.md)). This setting is a judgement call; a gentler
   version is the first candidate for the next model version
   ([011](../experiments/011-inactivity-revisited/README.md)).

## How a rating becomes a probability

The rating difference gives the chance of winning a single leg,
`p_leg = 1 / (1 + 10^(−difference / σ))`, and the match maths turns that into the chance of
winning a race of legs or sets. The scale σ is refitted on the match winners of the last
four months of leg-format matches (1508 when the model was frozen). Fitting on who won the
match rather than on the leg scores keeps long matches from looking more predictable than
they are ([002](../experiments/002-elo-settings/README.md)).

## What is not part of the model

The forecast adds three layers on top of the ratings, which do not change the ratings
themselves: the rating difference between a tour player and an outsider (fewer than 30
tour-level matches) is multiplied by 0.90; bookmaker odds are combined with the model where
they exist (margin removed with Shin's method, [015](../experiments/015-margin-removal/README.md);
70% market on the log-odds scale); and the simulation lets ratings move inside
each simulated tournament. These are described on the website's method pages.

## How good is it?

**Test:** walk-forward. Every tour-level match from 1 July 2025 to 1 November 2026 is
forecast using only results from before it: 8,029 matches, of which 887 at majors and the
World Championship (the main measure). Log loss: lower is better; a forecast of 50% for
every match scores 0.693.

| Model | Majors + WC | All | Favourite won (Maj+WC) |
|---|---|---|---|
| 50% for every match | 0.693 | 0.693 | – |
| Plain Elo (start 1500, K 32/24, its own expected score; like most public darts ratings) | 0.6378 | 0.6311 | 63.1% |
| Scoracle v1 | 0.6326 | 0.6290 | 62.9% |
| Scoracle v1.1 | 0.6196 | 0.6248 | 65.5% |
| Scoracle v1.2 | 0.6166 | 0.6227 | 66.8% |
| **Scoracle v1.3.1** | **0.6154** | **0.6224** | **66.7%** |

**Is the difference real?** A paired bootstrap (2,000 resamples of the 887 matches):

| Comparison | Gain on Majors + WC | 95% interval | Newer better in |
|---|---|---|---|
| v1.3.1 vs plain Elo | +0.022 | +0.007 to +0.037 | 100% of resamples |
| v1.1 vs v1 | +0.013 | −0.001 to +0.027 | 96% of resamples |
| v1.2 vs v1.1 | +0.003 | −0.001 to +0.007 | 91% of resamples |
| v1.3.1 vs v1.2 | +0.001 | −0.001 to +0.003 | 92% of resamples |

All numbers come from `uv run python scripts/darts/validation_report.py`, which writes
`reports/darts-validation.json`.

**Calibration:** over all 8,029 test matches the favourites won within about one percentage
point of the predicted probability in every band from 50% to 100%, and no global adjustment
of confidence would improve the score by more than 0.0004
([012](../experiments/012-model-review/README.md)). The exception is the World Championship
itself: favourites were given 75.0% and won 70.1%, on one edition of 127 matches.

## Overfitting: how sure can I be?

**Safeguards**

- Every forecast uses only the past (walk-forward), and same-day matches are ordered by
  round.
- Choices were made on six separate quarters (rolling origin); the main changes helped in
  5 or 6 of them, which luck rarely produces.
- Few settings: about six, tested on thousands of matches.
- Several attractive ideas were rejected when the numbers did not support them (a stage
  bonus, opponent weighting, recency boosts).

**What remains**

- **Selection effect.** About 40 variants were tried on the same 16 months of data. Even with
  rolling origin, the best of many tries looks a little better than it will be on new data.
  The bootstrap measures luck in the matches, not this selection effect.
- **Weaker settings.** K 48 at majors helped on average but only in 3 of 6 quarters.
- **Few World Championships.** Only one edition (127 matches) lies in the test period.

**Unseen test, fixed in advance**

The 2026/27 World Championship itself, forecast by the frozen model **without any change**
to the model. A second test, on the matches played after the end of the data up to early
December 2026 (Grand Slam of Darts, Players Championship Finals), was planned and then
dropped before any of those matches was scored; their results only update the ratings.

**Bottom line:** the gain over a plain Elo is clearly larger than chance, and the main
choices were consistent across periods. I expect the real gain to be somewhat smaller than
measured, because of the selection effect. The 2026/27 World Championship, played after the
model was frozen, is the out-of-sample test of this expectation.

## Known limitations

- Tour players are slightly overrated against outsiders: 69.9% predicted, 65.7% won, over
  1,442 matches. The forecast corrects this with the 0.90 factor, and bookmaker odds help
  further.
- No information on how well players throw (three-dart averages need a paid data plan), who
  throws first, or news such as injuries.
- A small form effect is left unused: the player in better recent form wins about 2
  percentage points more often than the ratings say ([012](../experiments/012-model-review/README.md)).
- The batch-fit period is fixed at the start of the data window.

## Reproduce

```bash
uv run python scripts/darts/audit_darts_data.py       # check the data
uv run python scripts/darts/walk_forward.py           # evaluate the current model
uv run python scripts/darts/validation_report.py      # versions, bootstrap, calibration
uv run python scripts/darts/elo_ranking.py            # write reports/darts-elo-ranking.md and .csv
```

## Versions

| Version | Name | Change |
|---|---|---|
| v1 | `darts-elo-v1` | Tuned Elo (K per event type, inactivity), cleaned data |
| v1.1 | `darts-elo-v1.1` | Batch-fit starting ratings; inactivity towards the outsider level |
| v1.2 | `darts-elo-v1.2` | Margin of victory |
| v1.3 | `darts-elo-v1.3` | Lower K for top players |
| **v1.3.1** | `darts-elo-v1.3.1` | Same model; same-day ties ordered by match id, so every run gives identical numbers |
