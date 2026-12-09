"""Project paths and secrets.

API keys live in a gitignored `.env` file in the project root (template: `.env.example`).
They are read into environment variables and never printed or committed.
"""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
ENV_FILE = PROJECT_ROOT / ".env"
DATA_DIR = PROJECT_ROOT / "data"
DATABASE_PATH = DATA_DIR / "scoracle.duckdb"


def load_env(path: Path = ENV_FILE) -> None:
    """Read KEY=value lines from .env into the environment (existing values win)."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"'))


def require_env(name: str) -> str:
    """Return a secret from the environment, with a helpful error if it's missing."""
    load_env()
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"{name} is not set. Add it to .env (see .env.example).")
    return value
