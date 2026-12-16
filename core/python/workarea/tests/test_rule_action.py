"""Tests for workarea.rule_action module."""

import pytest
from utils.utils_for_unit_tests import compare
from workarea.rule_action import RuleAction


@pytest.mark.parametrize(
    ("member", "value"),
    [
        pytest.param(RuleAction.LINK, "link", id="link"),
        pytest.param(RuleAction.COPY, "copy", id="copy"),
        pytest.param(RuleAction.IGNORE, "ignore", id="ignore"),
    ],
)
def test_ruleaction_valid_member_has_string_value(member, value) -> None:
    """It compares equal to its string value."""
    assert compare("eq", member, value)


def test_ruleaction_valid_is_str_instance() -> None:
    """It is a str subclass."""
    assert compare("eq", isinstance(RuleAction.LINK, str), True)


def test_ruleaction_valid_built_from_value() -> None:
    """It is built from its value."""
    assert compare("is", RuleAction("copy"), RuleAction.COPY)


def test_ruleaction_invalid_unknown_value_raises() -> None:
    """It rejects an unknown value."""
    with pytest.raises(ValueError):
        RuleAction("move")
