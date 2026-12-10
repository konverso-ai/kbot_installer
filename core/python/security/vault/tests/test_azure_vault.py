"""Tests for security.vault.azure_vault."""

import pytest

from security.vault.azure_vault import AzureVault
from utils.utils_for_unit_tests import compare


def test_get_valid_returns_secret_value(azure_vault: AzureVault, mock_clients) -> None:
    mock_clients["my-vault"].get_secret.return_value.value = "super-secret"

    assert compare("eq", azure_vault.get("my-vault::db-password"), "super-secret")


def test_get_valid_reads_the_secret_named_in_the_key(azure_vault: AzureVault, mock_clients) -> None:
    azure_vault.get("my-vault::db-password")

    mock_clients["my-vault"].get_secret.assert_called_once_with("db-password")


def test_get_valid_routes_key_to_its_own_key_vault(azure_vault: AzureVault, mock_clients) -> None:
    mock_clients["vault-a"].get_secret.return_value.value = "a-secret"
    mock_clients["vault-b"].get_secret.return_value.value = "b-secret"

    assert compare("eq", azure_vault.get("vault-b::s"), "b-secret")


def test_get_valid_builds_one_backend_per_key_vault(azure_vault: AzureVault, mock_backend_factory) -> None:
    list(map(azure_vault.get, ("vault-a::one", "vault-a::two", "vault-b::one")))

    assert compare("eq", mock_backend_factory.call_count, 2)


def test_get_invalid_raises_value_error_on_malformed_key(azure_vault: AzureVault) -> None:
    with pytest.raises(ValueError, match="Invalid vault key"):
        azure_vault.get("no-separator")


def test_get_invalid_raises_runtime_error_without_client(azure_vault: AzureVault, mock_backend) -> None:
    mock_backend.get_client.side_effect = lambda: None

    with pytest.raises(RuntimeError, match="Azure Key Vault client unavailable"):
        azure_vault.get("my-vault::db-password")


def test_get_invalid_raises_runtime_error_when_secret_has_no_value(azure_vault: AzureVault, mock_clients) -> None:
    mock_clients["my-vault"].get_secret.return_value.value = None

    with pytest.raises(RuntimeError, match="has no value"):
        azure_vault.get("my-vault::db-password")


def test_set_valid_stores_secret_in_named_key_vault(azure_vault: AzureVault, mock_clients) -> None:
    azure_vault.set("my-vault::token", "value")

    mock_clients["my-vault"].set_secret.assert_called_once_with("token", "value")


def test_set_invalid_raises_value_error_on_malformed_key(azure_vault: AzureVault) -> None:
    with pytest.raises(ValueError, match="Invalid vault key"):
        azure_vault.set("no-separator", "value")
