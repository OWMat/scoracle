"""Sanity checks on the downloaded darts data. Run after every new download.

    uv run python scripts/darts/audit_darts_data.py

Each check prints OK or WARN with a short explanation.
"""

import sys

import duckdb

from scoracle.core.db import connect
from scoracle.sports.darts.backtest import CLEAN_MATCHES_SQL
from scoracle.sports.darts.elo import MAJOR_COMPETITIONS, ROUND_ORDER, WORLD_CHAMPIONSHIP_ID


def report(ok: bool, title: str, detail: str = "") -> None:
    print(f"[{'OK' if ok else 'WARN'}] {title}" + (f": {detail}" if detail else ""))


def one(con: duckdb.DuckDBPyConnection, sql: str, params: list | None = None):
    return con.execute(sql, params or []).fetchone()[0]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    con = connect()

    total = one(con, "SELECT count(*) FROM darts_results")
    first, last = con.execute("SELECT min(played_on), max(played_on) FROM darts_results").fetchone()
    print(f"{total} matches, {first} to {last}\n")

    # 1. Same match stored twice (also under another event or date); load_matches removes these
    clean = one(con, f"SELECT count(*) FROM ({CLEAN_MATCHES_SQL})")
    dupes = total - clean
    report(
        dupes / total < 0.02,
        "Duplicates removed by cleaning",
        f"{dupes} copies of other matches ({dupes / total:.1%}); {clean} matches after cleaning",
    )

    # 2. Scores make sense: winner has more legs/sets than loser
    bad_scores = one(
        con,
        """SELECT count(*) FROM darts_results
           WHERE winner_score IS NULL OR loser_score IS NULL OR winner_score <= loser_score""",
    )
    report(
        bad_scores / total < 0.01, "Scores consistent", f"{bad_scores} missing or winner <= loser"
    )

    # 3. A player can't play themselves; ids present
    self_play = one(con, "SELECT count(*) FROM darts_results WHERE winner_id = loser_id")
    report(self_play == 0, "No player against themselves", f"{self_play} found")

    # 4. Same name, different player ids (would split a player's history in two)
    split_names = con.execute(
        """SELECT name, count(DISTINCT pid) FROM (
             SELECT winner_name AS name, winner_id AS pid FROM darts_results
             UNION SELECT loser_name, loser_id FROM darts_results)
           WHERE name IS NOT NULL GROUP BY name HAVING count(DISTINCT pid) > 1"""
    ).fetchall()
    report(
        not split_names, "One id per player name", f"{len(split_names)} names: {split_names[:5]}"
    )

    # 5. Missing player names
    no_name = one(
        con, "SELECT count(*) FROM darts_results WHERE winner_name IS NULL OR loser_name IS NULL"
    )
    report(no_name / total < 0.01, "Player names present", f"{no_name} matches with a missing name")

    # 6. Rounds we can't order within a day
    unknown_rounds = con.execute(
        "SELECT round, count(*) FROM darts_results GROUP BY round ORDER BY 2 DESC"
    ).fetchall()
    unknown = [(r, n) for r, n in unknown_rounds if r not in ROUND_ORDER]
    report(
        sum(n for _, n in unknown) / total < 0.01,
        "Rounds known",
        f"unknown: {unknown}",
    )

    # 7. Every major competition: does it look like a professional event?
    print("\nMajor competitions (avg. world ranking of players who appear in the ranking):")
    for cid in sorted(MAJOR_COMPETITIONS):
        row = con.execute(
            """WITH m AS (SELECT * FROM darts_results WHERE competition_id = ?),
                    players AS (SELECT winner_id AS p FROM m UNION SELECT loser_id FROM m)
               SELECT any_value(m.event_name), count(DISTINCT m.match_id), min(m.played_on),
                      max(m.played_on),
                      (SELECT avg(position) FROM darts_rankings r JOIN players ON r.player_id = p),
                      (SELECT count(*) FROM players
                       WHERE p NOT IN (SELECT player_id FROM darts_rankings))
                        * 100.0 / (SELECT count(*) FROM players)
               FROM m""",
            [cid],
        ).fetchone()
        name, n, start, end, avg_rank, pct_unranked = row
        if n == 0:
            report(False, f"{cid}", "no matches in the data")
            continue
        looks_pro = pct_unranked < 50
        report(
            looks_pro,
            f"{cid} {name[:32]:<32}",
            f"{n:>4} matches {start}..{end}, avg rank {avg_rank or 0:5.1f}, "
            f"{pct_unranked:.0f}% unranked",
        )

    # 8. World Championship editions complete (127 matches with 128 players, 95 with 96)
    print("\nWorld Championship editions:")
    editions = con.execute(
        """SELECT CASE WHEN month(played_on) = 12 THEN year(played_on) ELSE year(played_on) - 1 END
                  AS season, count(*)
           FROM darts_results WHERE competition_id = ? AND tier NOT LIKE 'wdf%'
           GROUP BY 1 ORDER BY 1""",
        [WORLD_CHAMPIONSHIP_ID],
    ).fetchall()
    for season, n in editions:
        complete = n in (95, 127)
        note = "complete" if complete else "partial (season outside the download window?)"
        report(complete, f"{season}/{(season + 1) % 100:02d}", f"{n} matches, {note}")

    # 9. Months without data (gaps in the download)
    months = con.execute(
        """SELECT strftime(played_on, '%Y-%m') AS ym, count(*) FROM darts_results
           GROUP BY 1 ORDER BY 1"""
    ).fetchall()
    thin = [(ym, n) for ym, n in months if n < 300]
    print()
    report(not thin, "Every month has a normal amount of data", f"thin months: {thin}")
    con.close()


if __name__ == "__main__":
    main()
