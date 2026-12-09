# Game rules

One YAML file per Scorito game, named `scorito_<sport>_<event>_<year>.yaml`.

Scorito publishes only part of the rules up front, and they can change between editions.
So every rule is stored as a **fact** that records how sure we are of it:

| Status | Meaning |
|---|---|
| `confirmed` | Read in the app or on the Scorito site |
| `assumed` | Our best guess, with the reasoning in `note` |
| `unknown` | Not known yet; `value` is `null` |

## Updating a rule

1. Edit the value, status and source in the YAML file.
2. Run `uv run pytest`: the tests check that every rules file still loads and is valid.
3. Commit with a message like `Update darts WC 2027 rules: points per round confirmed`.
   Git keeps the history, so we can always see what changed and when.

To see which rules are still open:

```bash
uv run python -c "from scoracle.games.rules import load_rules, open_questions; print(open_questions(load_rules('events/darts-2026/rules/scorito_darts_wc_2027.yaml')))"
```
