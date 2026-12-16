"""Tests for the errors module."""

import pytest

from git.provider.errors import ProviderError
from utils.utils_for_unit_tests import compare


def test_providererror_valid_inherits_from_exception() -> None:
    """ProviderError is an Exception."""
    assert compare("eq", issubclass(ProviderError, Exception), True)


def test_providererror_invalid_can_be_raised() -> None:
    """ProviderError can be raised and caught."""
    with pytest.raises(ProviderError, match="Test error"):
        raise ProviderError("Test error")


def test_providererror_valid_keeps_message() -> None:
    """ProviderError keeps its message as string form."""
    assert compare("eq", str(ProviderError("Test error message")), "Test error message")
