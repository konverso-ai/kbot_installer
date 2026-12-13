"""Tests for azure_vault_backend module."""

from backend.azure_vault_backend import AzureVaultBackend
from utils.utils_for_unit_tests import compare


def test_azurevaultbackend_valid_builds_client_with_vault_url_and_credential(
    mock_secret_client, mock_azure_credentials
) -> None:
    """Test the SecretClient receives the vault URL and the token credential."""
    AzureVaultBackend(mock_azure_credentials, "myvault")

    mock_secret_client.assert_called_once_with(
        vault_url="https://myvault.vault.azure.net",
        credential=mock_azure_credentials.get_credential.return_value,
    )


def test_azurevaultbackend_valid_resolves_credential_once(
    mock_secret_client, mock_azure_credentials
) -> None:
    """Test the token credential is resolved exactly once."""
    AzureVaultBackend(mock_azure_credentials, "myvault")

    mock_azure_credentials.get_credential.assert_called_once_with()


def test_get_client_valid_returns_built_client(
    mock_secret_client, mock_azure_credentials
) -> None:
    """Test get_client returns the SecretClient built at construction."""
    backend = AzureVaultBackend(mock_azure_credentials, "myvault")

    assert compare("is", backend.get_client(), mock_secret_client.return_value)
