"""Tests for oci_vault_backend module."""

from backend.oci_vault_backend import OciVaultBackend
from utils.utils_for_unit_tests import compare


def test_ocivaultbackend_valid_builds_secrets_client_with_instance_principal_signer(
    mock_instance_principal_signer, mock_secrets_client, mock_vaults_client
) -> None:
    """Test the Secrets client is built with an empty config and the instance principal signer."""
    OciVaultBackend()

    mock_secrets_client.assert_called_once_with(
        config={}, signer=mock_instance_principal_signer.return_value
    )


def test_ocivaultbackend_valid_builds_vaults_client_with_instance_principal_signer(
    mock_instance_principal_signer, mock_secrets_client, mock_vaults_client
) -> None:
    """Test the Vaults client is built with an empty config and the instance principal signer."""
    OciVaultBackend()

    mock_vaults_client.assert_called_once_with(
        config={}, signer=mock_instance_principal_signer.return_value
    )


def test_get_client_valid_returns_secrets_client(
    mock_instance_principal_signer, mock_secrets_client, mock_vaults_client
) -> None:
    """Test get_client returns the Secrets client."""
    backend = OciVaultBackend()

    assert compare("is", backend.get_client(), mock_secrets_client.return_value)


def test_get_vaults_client_valid_returns_vaults_client(
    mock_instance_principal_signer, mock_secrets_client, mock_vaults_client
) -> None:
    """Test get_vaults_client returns the Vaults client."""
    backend = OciVaultBackend()

    assert compare("is", backend.get_vaults_client(), mock_vaults_client.return_value)
