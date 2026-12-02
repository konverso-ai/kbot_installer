"""Tests for errors.kb0002."""

import pytest

from errors.kb0002 import KB0002
from utils.utils_for_unit_tests import compare


def test_kb0002_valid_str_contains_code_and_message() -> None:
    assert compare("eq", str(KB0002()), "KB0002: Call to Konverso File Manager failed")


def test_kb0002_valid_level_default() -> None:
    assert compare("eq", KB0002().level, "warning")


def test_kb0002_invalid_raised_as_base_exception() -> None:
    with pytest.raises(KB0002):
        raise KB0002
