"""Tests for utils.product.parent module."""

import pytest
from pydantic import ValidationError

from utils.product.parent import Parent
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize("key", ["@name", "name"])
def test_parent_valid_accepts_alias_key(key: str) -> None:
    assert compare("eq", Parent.model_validate({key: "x"}).name, "x")


def test_parent_valid_accepts_field_name_keyword() -> None:
    assert compare("eq", Parent(name="x").name, "x")


def test_parent_valid_serializes_with_at_alias() -> None:
    assert compare("eq", Parent(name="x").model_dump(by_alias=True), {"@name": "x"})


def test_parent_invalid_requires_name() -> None:
    with pytest.raises(ValidationError, match="name"):
        Parent.model_validate({})
