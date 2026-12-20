# Scoracle

[![Scoracle: probabilistic forecasts for Scorito's sports prediction games](website/assets/social-card.png)](https://owmat.github.io/scoracle/)

**[Website](https://owmat.github.io/scoracle/)** ·
[Darts forecast](https://owmat.github.io/scoracle/darts-2026/) ·
[Method](https://owmat.github.io/scoracle/darts-2026/method/) ·
[Validation](https://owmat.github.io/scoracle/darts-2026/method/validation.html) ·
[Experiments](https://owmat.github.io/scoracle/darts-2026/method/experiments.html)

Probabilistic forecasts for the [Scorito](https://www.scorito.com) prediction games, built
from public match data. Each event gets a rating model, a simulation of the event, and the
entry with the highest expected points under the game's rules. The forecasts and the full
method are on the website.

In a walk-forward test on 887 matches at majors and the World Championship, the darts
rating model has a log loss of 0.615 against 0.638 for a plain Elo rating: a difference of
0.022, with a 95% bootstrap interval of 0.007 to 0.037
([validation](https://owmat.github.io/scoracle/darts-2026/method/validation.html)).

Scoracle only produces forecasts. Picks are entered in Scorito by hand; nothing in this
repository logs in to Scorito, submits picks or reads data from its website. Scoracle is an
independent personal project, not affiliated with or endorsed by Scorito.

## Events

| Event | Status | On the website |
|---|---|---|
| Darts: PDC World Championship 2026/27 | Current; model frozen as v1.3.1 | [Forecast](https://owmat.github.io/scoracle/darts-2026/) |
| Tennis: Australian Open, Roland Garros, Wimbledon 2027 | Planned | |
| Formula 1: 2027 season | Planned | |
| Cycling: Tour de France 2027 | Planned | |

## Approach

The sport decides the model; the sequence around it is the same for every event.

```mermaid
flowchart TD
    results[Results of past matches] --> ratings[Rating model]
    ratings --> match[Match probabilities]
    odds[Bookmaker odds] --> blend[Model and market combined]
    match --> blend
    draw[Draw or start list] --> simulation[Simulated events]
    blend --> simulation
    rules[Points table of the game] --> entry[Entry with the highest expected points]
    simulation --> entry
    entry --> scoring[Forecasts scored against the results]
```

## Darts: PDC World Championship 2026/27

### What is built

Elo ratings for about 4,800 players from about 31,500 PDC matches since November 2024 give
the probability of winning a leg, and from the match format the probability of winning a
match. Where a bookmaker prices a match, model and market are combined on the log-odds
scale. The 128-player bracket is then simulated 100,000 times, and the round probabilities
and the points table give the team of 20 and a captain per round. Each step is described,
with its equations, under [How it works](https://owmat.github.io/scoracle/darts-2026/method/).
The walk-forward test, the comparison of every model version, calibration and the known
weaknesses are on the [validation page](https://owmat.github.io/scoracle/darts-2026/method/validation.html)
and in the model card (`events/darts-2026/docs/darts-model.md`).

### Example output

An excerpt from the forecast before the tournament, stored in
`events/darts-2026/reports/wc-bracket-before.json`: the probability of winning a match in
each round, from 100,000 simulated tournaments on the real draw, with the bookmaker
odds of 11 December 2026, 17:24 (Dutch time), the last forecast before the first match.

| Player | Cat | Elo | wins R1 | wins R4 | wins QF | wins SF | wins F |
|---|---|---:|---:|---:|---:|---:|---:|
| Luke Humphries | A | 2236 | 93% | 70% | 58% | 36% | 31% |
| Luke Littler | A | 2213 | 96% | 62% | 51% | 34% | 29% |
| Gerwyn Price | A | 2179 | 93% | 42% | 28% | 17% | 5.1% |
| Nathan Aspinall | B | 2058 | 83% | 37% | 13% | 5.4% | 3.4% |
| Kevin Doets | B | 2079 | 96% | 21% | 13% | 5.2% | 3.3% |

## Running it

<details>
<summary><b>Requirements</b></summary>

- [uv](https://docs.astral.sh/uv/), which installs Python 3.12 and the dependencies.
- [Quarto](https://quarto.org), only to build the website (tested with 1.11).

</details>

<details>
<summary><b>Installation</b></summary>

```bash
git clone https://github.com/OWMat/scoracle.git
cd scoracle
uv sync
```

</details>

<details>
<summary><b>Usage</b></summary>

From the report files in this repository:

```bash
uv run pytest                                  # run the tests
uv run python scripts/build_site.py --open     # build the website and open it
```

For the darts event, with match data downloaded into the local database:

```bash
uv run python scripts/darts/ingest_darts.py --from 2024-11-01 --to 2026-11-01   # download results
uv run python scripts/darts/walk_forward.py                     # evaluate the rating model
uv run python scripts/darts/validation_report.py                # versions, bootstrap, calibration
uv run python scripts/darts/darts_forecast.py                   # simulate, pick team and captain
uv run python scripts/darts/fetch_darts_odds.py                 # download bookmaker odds
```

</details>

<details>
<summary><b>Repository structure</b></summary>

Shared code is separate from what belongs to one sport or one event, so a new event adds
folders and leaves the existing ones as they are.

```
src/scoracle/          the installable package
  core/                configuration and the local DuckDB database
  sources/             data adapters: DartsAPI, OddsPapi, Wikipedia
  sports/<sport>/      the models of one sport (darts: Elo, match probabilities, odds, simulation)
  games/               Scorito rules, scoring, team and captain
scripts/               entry points: website build, link check
  <sport>/             one sport's entry points (darts: download data, evaluate, forecast, odds)
tests/                 pytest tests, one folder per sport
events/<event>/        one event: Scorito rules, tournament input, reports, model card, experiments
website/               the Quarto website: pages, styling, settings, one folder per event
```

</details>

<details>
<summary><b>Tests</b></summary>

```bash
uv run pytest                                  # unit tests for the models, the scoring and the site generators
uv run ruff check . && uv run ruff format --check .
```

</details>

## Data

| Source | Used for |
|---|---|
| [DartsAPI](https://dartsapi.com) | Darts: match results since November 2024, PDC Order of Merit |
| [OddsPapi](https://oddspapi.io) | Bookmaker match odds |
| [Wikipedia](https://en.wikipedia.org/) | Darts: results and draw during the tournament |

The match results and odds are not included in this repository, because the providers'
terms do not allow republishing them. The scripts download them into a local database
(`data/`, not tracked).

## Built with

Python 3.12, DuckDB, Pydantic, pytest, ruff, uv and Quarto.
