"""Tests for security.vault.secret_vault."""

import pytest

from security.vault.secret_vault import SecretVault
from utils.utils_for_unit_tests import compare


def test_get_valid_returns_delegate_value(mock_vault) -> None:
    assert compare("eq", SecretVault(vault=mock_vault).get("my-vault::db-password"), "super-secret")


def test_get_valid_delegates_key_unchanged(mock_vault) -> None:
    SecretVault(vault=mock_vault).get("my-vault::db-password")

    mock_vault.get.assert_called_once_with("my-vault::db-password")


def test_get_invalid_propagates_delegate_errors(mock_vault) -> None:
    mock_vault.get.side_effect = ValueError("Invalid vault key")

    with pytest.raises(ValueError, match="Invalid vault key"):
        SecretVault(vault=mock_vault).get("no-separator")
