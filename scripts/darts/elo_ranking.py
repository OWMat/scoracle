"""Write the current darts Elo ranking to events/darts-2026/reports/darts-elo-ranking.md.

    uv run python scripts/darts/elo_ranking.py            # top 150
    uv run python scripts/darts/elo_ranking.py --top 300

Open the file in VS Code and press Ctrl+Shift+V for a formatted view.
"""

import argparse
import csv
import sys
from datetime import date
from pathlib import Path

from event import REPORTS

from scoracle.core.config import PROJECT_ROOT
from scoracle.core.db import connect
from scoracle.sports.darts.forecast import MODEL_VERSION
from scoracle.sports.darts.ranking import current_ranking

OUTPUT = REPORTS / "darts-elo-ranking.md"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--top", type=int, default=150)
    args = parser.parse_args()

    con = connect()
    last_data = con.execute("SELECT max(played_on) FROM darts_results").fetchone()[0]
    ranking = current_ranking(con, on=date.today())
    con.close()

    lines = [
        "# Scoracle darts Elo ranking",
        "",
        f"Model {MODEL_VERSION} · results up to {last_data} · generated {date.today()} · "
        f"players with 30+ matches ({len(ranking)} in total)",
        "",
        "Elo includes inactivity decay up to the generation date. *World* = PDC Order of Merit.",
        "",
        "| # | Player | Elo | World | Record | Last match |",
        "|---:|---|---:|---:|---|---|",
    ]
    for p in ranking[: args.top]:
        world = p.world_rank if p.world_rank is not None else "–"
        record = f"{p.wins}-{p.losses}"
        lines.append(f"| {p.rank} | {p.name} | {p.elo:.0f} | {world} | {record} | {p.last_match} |")
    Path(OUTPUT).parent.mkdir(exist_ok=True)
    OUTPUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with OUTPUT.with_suffix(".csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["rank", "player", "elo", "world_rank", "wins", "losses", "last_match"])
        for p in ranking:  # everyone: the website looks up the whole tournament field
            writer.writerow(
                [p.rank, p.name, round(p.elo), p.world_rank or "", p.wins, p.losses, p.last_match]
            )
    print(f"Wrote top {args.top} to {OUTPUT.relative_to(PROJECT_ROOT)}")
    for p in ranking[:10]:
        print(f"  {p.rank:>3}. {p.name:<24} {p.elo:6.0f}")


if __name__ == "__main__":
    main()
