"""Tests for utils.product.loc_display_mapper module."""

import pytest
from pydantic import ValidationError

from utils.product.loc_display_mapper import LocDisplayMapper
from utils.product.loc_mapper import LocMapper
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize("field", ["name", "description"])
def test_locdisplaymapper_valid_defaults_to_none(field: str) -> None:
    assert compare("is", getattr(LocDisplayMapper(), field), None)


def test_locdisplaymapper_valid_parses_nested_dict() -> None:
    mapper = LocDisplayMapper(name={"en": "Demo"})  # type: ignore[arg-type]
    assert compare("eq", mapper.name, LocMapper(en="Demo"))


def test_locdisplaymapper_invalid_rejects_bad_nested_value() -> None:
    with pytest.raises(ValidationError, match="en"):
        LocDisplayMapper(description={"fr": "x"})  # type: ignore[arg-type]
