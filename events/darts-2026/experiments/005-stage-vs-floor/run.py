"""Experiment 005: stage vs floor. Do some players do better (or worse) in the arena than
their overall Elo says?

    uv run python events/darts-2026/experiments/005-stage-vs-floor/run.py
"""

import sys
from datetime import date

from scoracle.core.db import connect
from scoracle.sports.darts.backtest import load_matches
from scoracle.sports.darts.elo import EloConfig, Match, run_elo
from scoracle.sports.darts.stage import is_stage, stage_offsets
from scoracle.sports.darts.walkforward import MAIN_METRIC, walk_forward

TUNE = {"test_from": date(2025, 7, 1), "test_to": date(2026, 4, 30)}
HOLDOUT = {"test_from": date(2026, 5, 1), "test_to": None}
# Settings after experiment 004, pinned so this run stays reproducible.
BASE = EloConfig(
    elite_rating=None,
    k_major=48,
    inactivity_grace_days=60,
    inactivity_half_life_days=180,
    seed_until=None,
    mov_weight=0,
)
K_STAGE_VALUES = (0, 2, 4, 8, 16)
CHOSEN_K_STAGE = 4


def line(name: str, matches: list[Match], k_stage: float, window: dict) -> str:
    scores = walk_forward(matches, BASE, k_stage=k_stage, **window).scores()

    def ll(group: str, digits: int = 3) -> str:
        return f"{scores[group]['Elo + format'].log_loss:.{digits}f}" if group in scores else "-"

    return (
        f"{name:<22}{ll(MAIN_METRIC, 4):>9}{ll('All', 4):>9}{ll('European Tour'):>8}"
        f"{ll('Majors'):>8}{ll('World Championship'):>8}{ll('Players Championship'):>8}"
    )


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    con = connect()
    matches = load_matches(con)
    names = dict(con.execute("SELECT winner_id, winner_name FROM darts_results").fetchall())
    con.close()

    header = f"{'variant':<22}{'Maj+WC':>9}{'All':>9}{'ET':>8}{'Majors':>8}{'WC':>8}{'PC':>8}"
    print("TUNING (Jul 2025 - Apr 2026), log loss\n" + header)
    for k in K_STAGE_VALUES:
        print(line(f"k_stage = {k}", matches, k, TUNE))
    print("\nHOLDOUT (May - Nov 2026)\n" + header)
    print(line("k_stage = 0 (baseline)", matches, 0, HOLDOUT))
    print(line(f"k_stage = {CHOSEN_K_STAGE} (chosen)", matches, CHOSEN_K_STAGE, HOLDOUT))

    _, history = run_elo(matches, BASE)
    offsets = stage_offsets(history, CHOSEN_K_STAGE)
    stage_count: dict[str, int] = {}
    for rated in history:
        if is_stage(rated.match):
            for p in (rated.match.winner, rated.match.loser):
                stage_count[p] = stage_count.get(p, 0) + 1
    regulars = {p: o for p, o in offsets.items() if stage_count.get(p, 0) >= 40}
    ranked = sorted(regulars.items(), key=lambda kv: kv[1])
    print(f"\nStage offsets (k_stage={CHOSEN_K_STAGE}, players with 40+ stage matches)")
    print("Biggest stage bonus:")
    for p, o in ranked[::-1][:8]:
        print(f"  {o:+6.1f}  {names.get(p, p):<24} ({stage_count[p]} stage matches)")
    print("Biggest stage penalty:")
    for p, o in ranked[:8]:
        print(f"  {o:+6.1f}  {names.get(p, p):<24} ({stage_count[p]} stage matches)")


if __name__ == "__main__":
    main()
