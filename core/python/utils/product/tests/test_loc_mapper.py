"""Tests for utils.product.loc_mapper module."""

import pytest
from pydantic import ValidationError

from utils.product.loc_mapper import LocMapper
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    "kwargs, expected",
    [
        pytest.param({"en": "Hi"}, {"en": "Hi", "fr": None}, id="fr-defaults-none"),
        pytest.param({"en": "Hi", "fr": "Salut"}, {"en": "Hi", "fr": "Salut"}, id="both"),
    ],
)
def test_locmapper_valid_builds_from_kwargs(kwargs: dict, expected: dict) -> None:
    assert compare("eq", LocMapper(**kwargs).model_dump(), expected)


def test_locmapper_invalid_requires_en() -> None:
    with pytest.raises(ValidationError, match="en"):
        LocMapper()  # type: ignore[call-arg]
