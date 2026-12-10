"""Tests for workarea.workarea_rule module."""

from pathlib import Path

import pytest
from utils.utils_for_unit_tests import compare
from workarea.rule_action import RuleAction
from workarea.workarea_rule import WorkareaRule, WorkareaRules


@pytest.mark.parametrize(
    ("attribute", "expected"),
    [
        ("target", None),
        ("recursive", True),
        ("includes", []),
        ("excludes", []),
        ("placeholders", []),
        ("refresh", False),
    ],
)
def test_workarearule_valid_defaults(make_rule, attribute, expected) -> None:
    """It defaults the optional fields."""
    assert compare("eq", getattr(make_rule(), attribute), expected)


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        pytest.param({}, Path("a"), id="source-fallback"),
        pytest.param({"target": Path("other")}, Path("other"), id="target"),
    ],
)
def test_targetpath_valid_returns_target_or_source(make_rule, kwargs, expected) -> None:
    """It returns the target, falling back to the source."""
    assert compare("eq", make_rule(**kwargs).target_path(), expected)


def test_workarearule_valid_round_trips_through_json(make_rule) -> None:
    """It survives a JSON round trip."""
    rule = make_rule(
        target=Path("work/core"),
        action=RuleAction.COPY,
        recursive=False,
        includes=["*.py"],
        excludes=["*.pyc"],
        placeholders=["__KBOT_HOME__"],
        refresh=True,
    )

    assert compare("eq", WorkareaRule.from_json(rule.to_json(indent=None)), rule)


def test_workarearules_valid_iterates_rules(make_rule) -> None:
    """It iterates over its rules in order."""
    first, second = make_rule("a"), make_rule("b", RuleAction.COPY)

    assert compare("eq", list(WorkareaRules([first, second])), [first, second])


def test_workarearules_valid_len_counts_rules(make_rule) -> None:
    """It returns the number of rules."""
    assert compare("eq", len(WorkareaRules([make_rule()])), 1)


@pytest.mark.parametrize("index", [0, 1])
def test_workarearules_valid_getitem_returns_rule_at_index(make_rule, index) -> None:
    """It returns the rule at the index."""
    rules = [make_rule("a"), make_rule("b")]

    assert compare("eq", WorkareaRules(rules)[index], rules[index])


def test_workarearules_valid_from_json_builds_rules() -> None:
    """It builds the rules from a JSON list."""
    rules = WorkareaRules.from_json('[{"source": "core", "action": "link"}, {"source": "rest", "action": "copy"}]')

    assert compare("eq", [rule.action for rule in rules], [RuleAction.LINK, RuleAction.COPY])
