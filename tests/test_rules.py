from pathlib import Path

import pytest
from pydantic import ValidationError

from scoracle.games.rules import Fact, GameRules, Status, load_rules, open_questions

ROOT = Path(__file__).parent.parent
RULE_FILES = sorted(ROOT.glob("events/*/rules/*.yaml"))  # every event's Scorito rules
DARTS_RULES = ROOT / "events" / "darts-2026" / "rules" / "scorito_darts_wc_2027.yaml"


@pytest.mark.parametrize("path", RULE_FILES, ids=lambda p: p.name)
def test_every_rules_file_loads(path: Path) -> None:
    rules = load_rules(path)
    assert rules.game.id == path.stem


def test_darts_captain_multiplier_is_higher_from_quarter_final() -> None:
    rules = load_rules(DARTS_RULES)
    multiplier = rules.get("captain_multiplier")
    assert multiplier["R4"] == 3
    assert multiplier["QF"] == 4
    assert set(multiplier) == set(rules.get("rounds"))


def test_darts_sets_to_win_grow_per_round() -> None:
    rules = load_rules(DARTS_RULES)
    sets = rules.get("sets_to_win")
    assert list(sets) == rules.get("rounds")
    assert list(sets.values()) == sorted(sets.values())


def rules_with_open_question() -> GameRules:
    """The real rules with one fact reset to unknown, so these tests keep working once the
    real file has no open questions left."""
    rules = load_rules(DARTS_RULES)
    facts = rules.facts | {"points_per_round": Fact(value=None, status="unknown")}
    return rules.model_copy(update={"facts": facts})


def test_unknown_rule_cannot_be_used() -> None:
    with pytest.raises(LookupError):
        rules_with_open_question().get("points_per_round")


def test_open_questions_lists_unconfirmed_rules() -> None:
    questions = open_questions(rules_with_open_question())
    assert questions["points_per_round"] is Status.UNKNOWN
    assert "team_size" not in questions


def test_unknown_fact_with_value_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Fact(value=5, status="unknown")


def test_confirmed_fact_without_value_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Fact(value=None, status="confirmed")
