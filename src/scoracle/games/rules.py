"""Load Scorito game rules from YAML, keeping track of how certain each rule is."""

from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, model_validator


class Status(StrEnum):
    CONFIRMED = "confirmed"
    ASSUMED = "assumed"
    UNKNOWN = "unknown"


class Fact(BaseModel):
    """A single rule, with how sure we are of it and where it came from."""

    model_config = ConfigDict(extra="forbid")

    value: Any = None
    status: Status
    source: str | None = None
    note: str | None = None

    @model_validator(mode="after")
    def unknown_means_no_value(self) -> "Fact":
        if self.status is Status.UNKNOWN and self.value is not None:
            raise ValueError("a fact with status 'unknown' must have value null")
        if self.status is not Status.UNKNOWN and self.value is None:
            raise ValueError(f"a fact with status '{self.status}' needs a value")
        return self


class GameInfo(BaseModel):
    """Descriptive metadata about a Scorito game."""

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    sport: str
    format: str
    tournament: str
    info_url: str | None = None
    last_checked: date


class GameRules(BaseModel):
    """All rules for one game: metadata plus a set of named facts."""

    game: GameInfo
    facts: dict[str, Fact]

    def get(self, name: str) -> Any:
        """Return the value of a rule, or raise if it is still unknown."""
        fact = self.facts[name]
        if fact.status is Status.UNKNOWN:
            raise LookupError(f"rule '{name}' is still unknown: {fact.note}")
        return fact.value


def load_rules(path: str | Path) -> GameRules:
    """Read a rules YAML file. Every top-level key other than `game` is a fact."""
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    game = raw.pop("game")
    return GameRules(game=game, facts=raw)


def open_questions(rules: GameRules) -> dict[str, Status]:
    """Rules that are not confirmed yet, so we know what still needs checking."""
    return {
        name: fact.status
        for name, fact in rules.facts.items()
        if fact.status is not Status.CONFIRMED
    }
