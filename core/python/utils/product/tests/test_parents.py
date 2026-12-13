"""Tests for utils.product.parents module."""

import pytest

from utils.product.parent import Parent
from utils.product.parents import Parents
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    "value, expected",
    [
        pytest.param(None, [], id="none"),
        pytest.param([], [], id="empty-list"),
        pytest.param({"@name": "a"}, ["a"], id="single-dict"),
        pytest.param([{"@name": "a"}, {"name": "b"}], ["a", "b"], id="list"),
    ],
)
def test_parents_valid_normalizes_to_list(value: object, expected: list[str]) -> None:
    container = Parents.model_validate({"parent": value})
    assert compare("eq", [item.name for item in container.parent], expected)


def test_parents_valid_defaults_to_empty_list() -> None:
    assert compare("eq", Parents().parent, [])


def test_parents_valid_keeps_model_instances() -> None:
    item = Parent(name="a")
    assert compare("eq", Parents(**{"parent": [item]}).parent, [item])
