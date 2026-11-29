"""Tests for s3_storage_backend module."""

from backend.s3_storage_backend import S3StorageBackend
from utils.utils_for_unit_tests import compare


def test_s3storagebackend_valid_builds_config_from_pool_and_retry_settings(
    mock_s3_boto3_client, mock_s3_config, s3_credentials
) -> None:
    """Test the botocore Config receives the pool size and retry settings."""
    S3StorageBackend(s3_credentials)

    mock_s3_config.assert_called_once_with(
        max_pool_connections=5,
        retries={"mode": "standard", "max_attempts": 2},
    )


def test_s3storagebackend_valid_builds_client_with_region_endpoint_and_config(
    mock_s3_boto3_client, mock_s3_config, s3_credentials
) -> None:
    """Test the boto3 client receives the service, region, endpoint and Config."""
    S3StorageBackend(s3_credentials)

    mock_s3_boto3_client.assert_called_once_with(
        "s3",
        region_name="eu-west-3",
        endpoint_url=None,
        config=mock_s3_config.return_value,
    )


def test_get_client_valid_returns_built_client(
    mock_s3_boto3_client, mock_s3_config, s3_credentials
) -> None:
    """Test get_client returns the boto3 client built at construction."""
    backend = S3StorageBackend(s3_credentials)

    assert compare("is", backend.get_client(), mock_s3_boto3_client.return_value)
