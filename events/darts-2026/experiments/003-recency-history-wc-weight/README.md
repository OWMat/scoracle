# 003: Recency, older history, and extra weight for the World Championship

- **Sport / game:** darts, all tour-level matches
- **Status:** dropped (all three ideas), with a bug fix and a new lead
- **Code:** [`003-recency-history-wc-weight/run.py`](run.py)

## Questions

1. Does Elo weight recent matches enough? Darts is a mental game; the last half year should
   matter much more than results from over a year ago.
2. Should World Championship matches count extra?
3. Would downloading more years of history help, or just add noise?

## First: a leak in my own test

While checking whether I test on matches I trained on, I found that matches were sorted
by **date only**. Players Championship events are played in one day, and in **41%** of
same-day repeat appearances a later round was processed before an earlier one. So some
forecasts had already "seen" a result from later that day.

Fixed by sorting on date *and* round (`chronological_key` in `elo.py`). Re-running
experiment 002 changed the scores by at most 0.0006 (holdout 0.6293 → 0.6297); all its
conclusions still hold. Small effect, but now the test is clean.

## How I measured it

Walk-forward log loss ("Elo + format"), tuning period 1 Jul 2025 – 30 Apr 2026, holdout
1 May – 2 Nov 2026. Same setup as experiment 002.

## Results

**Theory first.** In Elo, a match's influence shrinks by about 3.5% with every newer match
(at K = 24). A top-64 player plays ~115 matches a year, so a result from 6 months ago still
counts for **~13%**, one from 12 months ago for **~2.5%**. Elo is already strongly recency
weighted.

**A. Memory length** (all K values scaled):

| K × | 0.5 | 0.75 | **1.0** | 1.25 | 1.5 |
|---|---|---|---|---|---|
| Log loss | 0.6281 | 0.6260 | **0.6254** | 0.6255 | 0.6260 |

Shorter memory doesn't help; the current setting is the best.

**B. World Championship weight:**

| K for World Championship | 32 (as majors) | 48 | 64 |
|---|---|---|---|
| Log loss (all) | 0.6254 | 0.6250 | 0.6249 |
| Log loss (World Ch.) | 0.571 | 0.569 | 0.569 |

A difference of 0.0005, based on only two editions in the data. Too small and too thin to act
on.

**C. Older history** (holdout, conversion fitted on the same 6 months each time):

| History before the holdout | 6 months | **12 months** | 18 months |
|---|---|---|---|
| Log loss | 0.6383 | **0.6305** | 0.6336 |

Six months isn't enough for ratings to settle; beyond a year adds nothing.

## Decision and lessons

- **No change** to memory length or World Championship weight.
- **No extra history download.** Saves ~350 API calls per two years of data.
- **Lesson:** "recent form matters most" was already true in the model. Testing it stopped
  me from adding a recency boost that would have made things worse.
- **Lesson:** questioning my own evaluation found a real (if small) leak.

## New lead: inactive players

Investigating Krčmar (world #143 but #22 in my Elo): a real player (beat Gian van Veen
twice on the European Tour in 2025) whose rating is inflated by a weak qualifier pool
(58-11 in Eastern Europe Qualifiers) and **frozen since his last match in March 2026**.
8 of my Elo top 64 haven't played for 4+ months, several of them international
qualifiers who often reach the World Championship and land in Scorito's low categories.
Candidate for experiment 004: handle inactivity (e.g. let ratings drift back or become
less certain during long breaks).
