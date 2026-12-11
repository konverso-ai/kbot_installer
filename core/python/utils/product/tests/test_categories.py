"""Tests for utils.product.categories module."""

import pytest

from utils.product.category import Category
from utils.product.categories import Categories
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
def test_categories_valid_normalizes_to_list(value: object, expected: list[str]) -> None:
    container = Categories.model_validate({"category": value})
    assert compare("eq", [item.name for item in container.category], expected)


def test_categories_valid_defaults_to_empty_list() -> None:
    assert compare("eq", Categories().category, [])


def test_categories_valid_keeps_model_instances() -> None:
    item = Category(name="a")
    assert compare("eq", Categories(**{"category": [item]}).category, [item])
