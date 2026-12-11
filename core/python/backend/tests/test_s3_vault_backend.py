"""Tests for s3_vault_backend module."""

from backend.s3_vault_backend import S3VaultBackend
from utils.utils_for_unit_tests import compare


def test_s3vaultbackend_valid_builds_config_from_pool_and_retry_settings(
    mock_vault_boto3_client, mock_vault_config, s3_credentials
) -> None:
    """Test the botocore Config receives the pool size and retry settings."""
    S3VaultBackend(s3_credentials)

    mock_vault_config.assert_called_once_with(
        max_pool_connections=5,
        retries={"mode": "standard", "max_attempts": 2},
    )


def test_s3vaultbackend_valid_builds_client_with_region_endpoint_and_config(
    mock_vault_boto3_client, mock_vault_config, s3_credentials
) -> None:
    """Test the boto3 client receives the service, region, endpoint and Config."""
    S3VaultBackend(s3_credentials)

    mock_vault_boto3_client.assert_called_once_with(
        service_name="secretsmanager",
        region_name="eu-west-3",
        endpoint_url=None,
        config=mock_vault_config.return_value,
    )


def test_get_client_valid_returns_built_client(
    mock_vault_boto3_client, mock_vault_config, s3_credentials
) -> None:
    """Test get_client returns the boto3 client built at construction."""
    backend = S3VaultBackend(s3_credentials)

    assert compare("is", backend.get_client(), mock_vault_boto3_client.return_value)
