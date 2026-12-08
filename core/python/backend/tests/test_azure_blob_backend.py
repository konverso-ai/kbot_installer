"""Tests for azure_blob_backend module."""

from backend.azure_blob_backend import AzureBlobBackend
from utils.utils_for_unit_tests import compare

ACCOUNT_URL = "https://account.blob.core.windows.net"


def test_azureblobbackend_valid_builds_client_with_account_url_and_credential(
    mock_blob_service_client, mock_azure_credentials
) -> None:
    """Test the BlobServiceClient receives the account URL and the token credential."""
    AzureBlobBackend(ACCOUNT_URL, mock_azure_credentials)

    mock_blob_service_client.assert_called_once_with(
        account_url=ACCOUNT_URL,
        credential=mock_azure_credentials.get_credential.return_value,
    )


def test_azureblobbackend_valid_resolves_credential_once(
    mock_blob_service_client, mock_azure_credentials
) -> None:
    """Test the token credential is resolved exactly once."""
    AzureBlobBackend(ACCOUNT_URL, mock_azure_credentials)

    mock_azure_credentials.get_credential.assert_called_once_with()


def test_get_client_valid_returns_built_client(
    mock_blob_service_client, mock_azure_credentials
) -> None:
    """Test get_client returns the BlobServiceClient built at construction."""
    backend = AzureBlobBackend(ACCOUNT_URL, mock_azure_credentials)

    assert compare("is", backend.get_client(), mock_blob_service_client.return_value)
