"""Tests for s3_vault_backend module."""

import pytest

from backend.s3_vault_backend import S3VaultBackend
from credentials.s3_credentials import S3Credentials
from utils.utils_for_unit_tests import compare


@pytest.fixture
def credentials(monkeypatch: pytest.MonkeyPatch) -> S3Credentials:
    """Provide S3 connection config with small, non-default pool and retry values.

    Replaces: nothing (sets AWS_DEFAULT_REGION through monkeypatch).
    Kind: data.
    Behaviour: region eu-west-3, no endpoint, pool 5, retries 2.
    Not exercised: boto3 default credential chain.
    Scope: function (environment is restored after each test).
    """
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-west-3")
    return S3Credentials(max_pool_connections=5, retry_max_attempts=2)


def test_s3vaultbackend_valid_builds_config_from_pool_and_retry_settings(
    mock_vault_boto3_client, mock_vault_config, credentials
) -> None:
    """Test the botocore Config receives the pool size and retry settings."""
    S3VaultBackend(credentials)

    mock_vault_config.assert_called_once_with(
        max_pool_connections=5,
        retries={"mode": "standard", "max_attempts": 2},
    )


def test_s3vaultbackend_valid_builds_client_with_region_endpoint_and_config(
    mock_vault_boto3_client, mock_vault_config, credentials
) -> None:
    """Test the boto3 client receives the service, region, endpoint and Config."""
    S3VaultBackend(credentials)

    mock_vault_boto3_client.assert_called_once_with(
        service_name="secretsmanager",
        region_name="eu-west-3",
        endpoint_url=None,
        config=mock_vault_config.return_value,
    )


def test_get_client_valid_returns_built_client(
    mock_vault_boto3_client, mock_vault_config, credentials
) -> None:
    """Test get_client returns the boto3 client built at construction."""
    backend = S3VaultBackend(credentials)

    assert compare("is", backend.get_client(), mock_vault_boto3_client.return_value)
