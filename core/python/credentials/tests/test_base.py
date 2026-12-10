"""Tests for credentials.base module."""

import pytest

from credentials import base
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    "name",
    ["CredentialsBase", "StorageCredentialsBase", "ClientSecretCredentialsBase", "AuthCredentialsBase"],
)
def test_protocols_valid_are_protocols(name: str) -> None:
    """Test every credentials base class is a typing Protocol."""
    assert compare("eq", getattr(base, name)._is_protocol, True)
