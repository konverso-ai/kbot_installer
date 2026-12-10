"""Tests for backend base module."""

from backend.base import BackendBase
from utils.utils_for_unit_tests import compare


def test_get_client_valid_default_implementation_returns_none() -> None:
    """Test the protocol's default get_client body returns None."""
    assert compare("is", BackendBase.get_client(object()), None)
