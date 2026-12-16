"""Tests for upgradable.errors."""

from upgradable.errors import UpgradeError
from utils.utils_for_unit_tests import compare


def test_upgradeerror_valid_is_an_exception_subclass() -> None:
    assert compare("eq", issubclass(UpgradeError, Exception), True)
