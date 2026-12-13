"""Tests for credentials.s3_credentials module."""

import pytest
from pydantic import ValidationError

from credentials.s3_credentials import S3Credentials
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    ("attribute", "expected"),
    [
        pytest.param("region_name", "eu-west-1", id="region"),
        pytest.param("endpoint_url", None, id="endpoint"),
        pytest.param("max_pool_connections", 10, id="pool"),
        pytest.param("retry_max_attempts", 3, id="retries"),
    ],
)
def test_s3credentials_valid_defaults(attribute: str, expected: object) -> None:
    """Test the default connection settings."""
    assert compare("eq", getattr(S3Credentials(), attribute), expected)


def test_regionname_valid_read_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test the region is read from AWS_DEFAULT_REGION."""
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-2")

    assert compare("eq", S3Credentials().region_name, "us-east-2")


def test_endpointurl_valid_read_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test the endpoint is parsed as an HTTP URL."""
    monkeypatch.setenv("ENDPOINT_URL", "http://minio:9000")

    assert compare("eq", str(S3Credentials().endpoint_url), "http://minio:9000/")


@pytest.mark.parametrize("field", ["MAX_POOL_CONNECTIONS", "RETRY_MAX_ATTEMPTS"])
def test_s3credentials_invalid_non_positive_count(monkeypatch: pytest.MonkeyPatch, field: str) -> None:
    """Test counts below 1 are rejected."""
    monkeypatch.setenv(field, "0")

    with pytest.raises(ValidationError):
        S3Credentials()


def test_missingenvvars_valid_returns_empty() -> None:
    """Test no environment variable is required."""
    assert compare("eq", S3Credentials().missing_env_vars(), [])


def test_storagekwargs_valid_returns_empty() -> None:
    """Test no storage kwargs are added."""
    assert compare("eq", S3Credentials().storage_kwargs(), {})
