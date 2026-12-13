"""Tests for errors.kb11111."""

import pytest

from errors.kb11111 import KB11111
from utils.utils_for_unit_tests import compare


def test_kb11111_valid_str_contains_code_and_message() -> None:
    assert compare("eq", str(KB11111()), "KB11111: Database running out of threads")


def test_kb11111_valid_level_default() -> None:
    assert compare("eq", KB11111().level, "warning")


def test_kb11111_invalid_raised_as_base_exception() -> None:
    with pytest.raises(KB11111):
        raise KB11111
