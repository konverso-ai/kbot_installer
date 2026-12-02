"""Tests for utils.product.build module."""

import pytest

from utils.product.build import Build
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize("field", ["timestamp", "branch", "commit"])
def test_build_valid_defaults_to_empty_string(field: str) -> None:
    assert compare("eq", getattr(Build(), field), "")


def test_build_valid_keeps_given_values() -> None:
    build = Build(timestamp="ts", branch="main", commit="abc")
    assert compare("eq", build.model_dump(), {"timestamp": "ts", "branch": "main", "commit": "abc"})
