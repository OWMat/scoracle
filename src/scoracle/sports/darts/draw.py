"""Bracket draws: a placeholder until the real draw is known, and late changes to a draw.

Assumed World Championship format (to confirm at the real draw, ~30 November): 128 players,
the top 32 of the Order of Merit are seeded and kept apart, the other 96 are drawn at random.
Each seed opens against an unseeded player; the remaining unseeded players meet each other.
"""

import random
from collections.abc import Sequence


def seed_order(n_seeds: int) -> list[int]:
    """Seed numbers in bracket order, so that seed 1 and 2 can only meet in the final,
    1-4 only in the semi-finals, and so on. For 8 seeds: [1, 8, 4, 5, 2, 7, 3, 6]."""
    if n_seeds < 1 or n_seeds & (n_seeds - 1):
        raise ValueError(f"number of seeds must be a power of two, got {n_seeds}")
    order = [1]
    while len(order) < n_seeds:
        size = 2 * len(order)
        order = [s for seed in order for s in (seed, size + 1 - seed)]
    return order


def seeded_draw(seeds: Sequence[str], unseeded: Sequence[str], rng: random.Random) -> list[str]:
    """A full draw in bracket order: seeds in fixed sections, everyone else at random.

    `seeds` is ordered best first. The bracket is cut into as many equal sections as there
    are seeds; each section starts with its seed, followed by randomly drawn unseeded players.
    """
    total = len(seeds) + len(unseeded)
    if total % len(seeds):
        raise ValueError(f"{total} players can't be split evenly over {len(seeds)} seeds")
    per_section = total // len(seeds) - 1
    pool = list(unseeded)
    rng.shuffle(pool)
    draw = []
    for i, seed_number in enumerate(seed_order(len(seeds))):
        draw.append(seeds[seed_number - 1])
        draw.extend(pool[i * per_section : (i + 1) * per_section])
    return draw


def replace_player(draw: Sequence[str], out: str, replacement: str) -> list[str]:
    """A withdrawal before the tournament: the replacement takes over the bracket slot."""
    if out not in draw:
        raise ValueError(f"{out} is not in the draw")
    if replacement in draw:
        raise ValueError(f"{replacement} is already in the draw")
    return [replacement if player == out else player for player in draw]
