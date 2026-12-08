"""Tests for utils.as_list module."""

import pytest

from utils.as_list import as_list
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, []),
        ("", []),
        ([], []),
        (0, []),
        ("a", ["a"]),
        (3, [3]),
        (["a", "b"], ["a", "b"]),
    ],
)
def test_aslist_valid_normalizes_value_to_list(value, expected) -> None:
    assert compare("eq", as_list(value), expected)


def test_aslist_valid_returns_same_list_instance() -> None:
    items = ["a"]
    assert compare("is", as_list(items), items)
