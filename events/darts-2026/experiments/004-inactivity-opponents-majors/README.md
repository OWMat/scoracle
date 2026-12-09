# 004: Inactivity, opponent experience, and more weight for majors

- **Sport / game:** darts, majors + World Championship (main metric)
- **Status:** promoted (inactivity decay, major K 48); dropped (opponent experience)
- **Code:** [`004-inactivity-opponents-majors/run.py`](run.py)

## Background: what other rating systems do

| System | Idea |
|---|---|
| Chess (FIDE) | No decay for inactivity; K depends on experience and level |
| Glicko / Glicko-2 | Each rating has an uncertainty that grows during inactivity; results against uncertain opponents count less |
| Tennis Elo | Separate ratings per surface, blended with the overall rating; penalties after long layoffs |
| Football Elo | K by match importance (World Cup 60, friendlies 20) |
| NFL Elo | Ratings regress towards the mean between seasons |

## Hypotheses

1. **Inactivity:** a player who hasn't played for months is probably not as sharp as their
   last rating says (e.g. Krčmar: no match since March 2026, still #22 in my Elo). Let the
   rating drift back towards 1500 after a grace period.
2. **Opponent experience (Glicko-style):** wins against players the data barely knows (amateurs in
   qualifiers) should count less.
3. **Majors count more:** pressure is different on the big stage; experiment 003 found no
   effect from extra World Championship weight alone, but majors as a whole are a bigger
   sample.

## How I measured it

**New main metric:** walk-forward log loss on **majors + World Championship** (adopted
here), with "All" as a check. Also a "returning after break" group: matches where a
player hadn't played for 90+ days (small: 45 matches in the tuning period).

## Results (tuning period)

| Variant | Maj+WC | All | WC |
|---|---|---|---|
| Baseline | 0.6266 | 0.6254 | 0.571 |
| Inactivity, half-life 730 / 365 / 180 / 90 days | 0.6264 / 0.6262 / 0.6259 / 0.6255 | 0.6253 → 0.6247 | 0.570 → 0.567 |
| Opponent experience N = 10 / 20 / 40 | 0.6290 / 0.6309 / 0.6353 | worse | worse |
| Major K 40 / 48 / 64 | 0.6248 / 0.6238 / 0.6235 | 0.6255 / 0.6258 / 0.6273 | ~0.570 |
| **Chosen: inactivity 180d + major K 48** | **0.6232** | 0.6253 | 0.567 |

## Holdout check (never used for choosing)

| | Maj+WC | All |
|---|---|---|
| Baseline | 0.6414 | 0.6297 |
| **Chosen** | **0.6354** | **0.6279** |

## Decision and lessons

- **Promoted: inactivity decay** (60-day grace period, then the distance to 1500 halves every
  180 days). I chose 180 over 90 days: 90 was only 0.0004 better, and a gentler decline
  fits the idea that a break costs some sharpness, not all of it.
- **Promoted: major K 48.** It improves exactly the matches that matter most here. K 64 helped majors
  a little more but hurt everything else.
- **Dropped: opponent experience.** It made forecasts worse. Likely reason: newcomers in
  tour-level matches are often genuinely good (qualifiers, new tour card holders); when they
  beat an established player, that result *should* count. The amateur problem is already
  handled by the low K for qualifiers.
- Krčmar: #22 → **#61** (1698 → 1602 after eight months without a match).
- **Lesson:** a sensible-sounding idea borrowed from another system (Glicko's opponent
  weighting) doesn't automatically transfer. It has to pass the test.

## Still missing

- **Stage vs floor** (tennis-style surface ratings): some players do better on stage with a
  crowd than on the Players Championship floor. Next experiment (005).
- **Averages:** the biggest information gap. The data shows only who won, not how well they threw.
  Three-dart averages are available with a paid DartsAPI plan.
