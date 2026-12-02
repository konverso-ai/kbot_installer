"""Tests for workarea.workarea module."""

from pathlib import Path

import pytest
from pydantic import ValidationError
from utils.utils_for_unit_tests import compare
from workarea.rule_action import RuleAction
from workarea.workarea import Workarea
from workarea.workarea_rule import WorkareaRule


def test_workarea_valid_rules_default_to_empty_list() -> None:
    """It defaults rules to an empty list."""
    workarea = Workarea(installer_root=Path("/installer"), work_root=Path("/work"), products=[])

    assert compare("eq", workarea.rules, [])


def test_workarea_valid_keeps_rules() -> None:
    """It keeps the given rules."""
    rule = WorkareaRule(source=Path("core"), action=RuleAction.LINK)

    workarea = Workarea(installer_root=Path("/i"), work_root=Path("/w"), products=[], rules=[rule])

    assert compare("eq", workarea.rules, [rule])


@pytest.mark.parametrize(
    ("products", "expected"),
    [
        pytest.param([Path("kbot"), Path("snow")], [Path("kbot"), Path("snow")], id="paths"),
        pytest.param(["kbot"], [Path("kbot")], id="strings"),
    ],
)
def test_workarea_valid_coerces_products_to_paths(products, expected) -> None:
    """It keeps products as Path values, coercing strings."""
    workarea = Workarea(installer_root="/i", work_root="/w", products=products)

    assert compare("eq", workarea.products, expected)


@pytest.mark.parametrize("field", ["installer_root", "work_root"])
def test_workarea_valid_resolves_relative_roots(field) -> None:
    """It resolves relative roots to absolute paths."""
    kwargs = {"installer_root": "/i", "work_root": "/w", "products": [], field: "rel"}

    assert compare("eq", getattr(Workarea(**kwargs), field), Path("rel").resolve())


@pytest.mark.parametrize("missing_field", ["installer_root", "work_root", "products"])
def test_workarea_invalid_missing_required_field_raises(missing_field) -> None:
    """It rejects a payload without a required field."""
    kwargs = {"installer_root": "/i", "work_root": "/w", "products": []}
    del kwargs[missing_field]

    with pytest.raises(ValidationError):
        Workarea(**kwargs)
