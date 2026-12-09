"""The evaluation page: the forecasts scored against the results, round by round, from the
match probabilities stored in reports/wc-prediction-log.csv before each match."""

import csv
import math
from dataclasses import dataclass
from html import escape
from pathlib import Path

from site_html import ROUND_LABELS, fragment, preview_note, raw


@dataclass
class RoundScore:
    """How the forecast and my team did in one round."""

    round: str
    played: int = 0
    forecast: int = 0  # played matches that had a forecast beforehand
    favourite_won: int = 0
    winner_chance: float = 0.0  # summed chance the forecast gave to the winners
    log_loss: float = 0.0  # summed
    points: float = 0.0
    captain: str | None = None
    captain_won: bool | None = None


def load_predictions(reports: Path) -> dict[tuple[str, frozenset[str]], dict[str, float]]:
    """The last forecast logged for every match: (round, players) -> chance per player.

    A match leaves the log once its result is entered, so the last row is the forecast as
    it stood before the match."""
    path = reports / "wc-prediction-log.csv"
    if not path.exists():
        return {}
    predictions = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            p_a = float(row["p_a"])
            predictions[(row["round"], frozenset((row["player_a"], row["player_b"])))] = {
                row["player_a"]: p_a,
                row["player_b"]: 1 - p_a,
            }
    return predictions


def round_scores(data: dict, predictions: dict) -> list[RoundScore]:
    players = {p["name"]: p for p in data["players"]}
    scores = {r["name"]: RoundScore(r["name"]) for r in data["rounds"]}
    for result in data["results"]:
        score = scores[result["round"]]
        winner, loser = result["winner"], result["loser"]
        score.played += 1
        forecast = predictions.get((score.round, frozenset((winner, loser))))
        if forecast and not result["walkover"]:
            chance = min(max(forecast[winner], 0.001), 0.999)
            score.forecast += 1
            score.favourite_won += chance >= 0.5
            score.winner_chance += chance
            score.log_loss -= math.log(chance)
        captain = data["captains"].get(score.round)
        if captain in (winner, loser):
            score.captain, score.captain_won = captain, captain == winner
        if players[winner]["in_team"]:
            factor = data["captain_multiplier"][score.round] if captain == winner else 1
            score.points += data["points"][score.round][players[winner]["category"]] * factor
    return [score for score in scores.values() if score.played]


def scorecard(data: dict, scores: list[RoundScore]) -> str:
    """One tile per round, played or not, so the page shows from the start what will be
    scored. A round fills in as its results are entered."""
    by_round = {score.round: score for score in scores}
    matches = len(data["players"]) // 2
    tiles_html = []
    for round_info in data["rounds"]:
        name = round_info["name"]
        score = by_round.get(name)
        size = f"{matches} match{'es' if matches > 1 else ''}"
        if score is None:
            body = f'<span>{size}</span><span class="state">not played yet</span>'
            cls = "sc-rd pending"
        else:
            progress = size if score.played == matches else f"{score.played} of {matches} played"
            lines = [f"<span>{progress}</span>"]
            if score.forecast:
                lines += [
                    f"<span>favourite won {score.favourite_won} of {score.forecast}</span>",
                    f"<span>log loss {score.log_loss / score.forecast:.3f}</span>",
                ]
            lines.append(f'<span class="state">{score.points:g} points</span>')
            body, cls = "".join(lines), "sc-rd"
        tiles_html.append(f'<div class="{cls}"><b>{escape(ROUND_LABELS[name])}</b>{body}</div>')
        matches //= 2
    return raw(f'<div class="sc-rounds">{"".join(tiles_html)}</div>')


def render_results(data: dict, predictions: dict) -> str:
    scores = round_scores(data, predictions)
    if not scores:
        return fragment(
            preview_note(data),
            scorecard(data, scores),
            "The tournament has not started. After each round its tile shows how often the "
            "forecast favourite won, the log loss of the forecasts, and the points my team "
            "scored; a table below adds the mean probability assigned to the winner and the "
            "captain.",
        )

    def cells(score: RoundScore, label: str) -> str:
        if score.forecast:
            forecast = (
                f"<td>{score.favourite_won} of {score.forecast}</td>"
                f"<td>{score.winner_chance / score.forecast:.0%}</td>"
                f"<td>{score.log_loss / score.forecast:.3f}</td>"
            )
        else:
            forecast = "<td>–</td><td>–</td><td>–</td>"
        captain = "–"
        if score.captain:
            captain = f"{escape(score.captain)} ({'won' if score.captain_won else 'lost'})"
        return (
            f'<tr><td class="name">{label}</td><td>{score.played}</td>{forecast}'
            f'<td class="name">{captain}</td><td class="strong">{score.points:g}</td></tr>'
        )

    total = RoundScore("total")
    for score in scores:
        total.played += score.played
        total.forecast += score.forecast
        total.favourite_won += score.favourite_won
        total.winner_chance += score.winner_chance
        total.log_loss += score.log_loss
        total.points += score.points
    rows = "".join(cells(score, escape(ROUND_LABELS[score.round])) for score in scores)
    return fragment(
        preview_note(data),
        scorecard(data, scores),
        raw(
            '<div class="sc-scroll"><table class="sc-table"><thead><tr><th class="name">Round'
            "</th><th>Matches</th><th>Favourite won</th><th>Mean P(winner)</th><th>Log loss</th>"
            '<th class="name">Captain</th><th>My points</th></tr></thead><tbody>'
            + rows
            + cells(total, "<b>Total</b>")
            + "</tbody></table></div>"
        ),
        "*Favourite won* counts the matches won by the player to whom the forecast assigned "
        "more than 50%. *Mean P(winner)* is the average probability assigned to the eventual "
        "winner. Points include the captain's multiplier.",
    )
