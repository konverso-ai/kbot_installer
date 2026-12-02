"""Tests for security.vault.s3_vault."""

from contextlib import suppress

import pytest
from botocore.exceptions import ClientError

from security.vault.s3_vault import S3Vault
from utils.utils_for_unit_tests import compare


def _not_found() -> ClientError:
    return ClientError({"Error": {"Code": "ResourceNotFoundException"}}, "GetSecretValue")


@pytest.mark.parametrize(
    "secret",
    [
        pytest.param({"SecretString": '{"db-password": "super-secret", "other": "x"}'}, id="string"),
        pytest.param({"SecretBinary": b'{"db-password": "super-secret"}'}, id="binary"),
    ],
)
def test_get_valid_returns_json_field_of_secret(s3_vault: S3Vault, mock_sm_client, secret: dict) -> None:
    mock_sm_client.get_secret_value.return_value = secret

    assert compare("eq", s3_vault.get("prod/db::db-password"), "super-secret")


def test_get_valid_reads_the_secret_named_in_the_key(s3_vault: S3Vault, mock_sm_client) -> None:
    mock_sm_client.get_secret_value.return_value = {"SecretString": '{"db-password": "x"}'}

    s3_vault.get("prod/db::db-password")

    mock_sm_client.get_secret_value.assert_called_once_with(SecretId="prod/db")


def test_get_invalid_raises_runtime_error_on_missing_field(s3_vault: S3Vault, mock_sm_client) -> None:
    mock_sm_client.get_secret_value.return_value = {"SecretString": '{"other": "x"}'}

    with pytest.raises(RuntimeError, match="not found in secret"):
        s3_vault.get("prod/db::db-password")


def test_get_invalid_raises_value_error_on_malformed_key(s3_vault: S3Vault) -> None:
    with pytest.raises(ValueError, match="Invalid vault key"):
        s3_vault.get("no-separator")


def test_get_invalid_raises_runtime_error_without_client(mock_backend) -> None:
    mock_backend.get_client.return_value = None

    with pytest.raises(RuntimeError, match="Secrets Manager client unavailable"):
        S3Vault(backend=mock_backend).get("prod/db::db-password")


def test_set_valid_rewrites_secret_with_field_replaced(s3_vault: S3Vault, mock_sm_client) -> None:
    mock_sm_client.get_secret_value.return_value = {"SecretString": '{"db-password": "old", "other": "x"}'}

    s3_vault.set("prod/db::db-password", "new")

    mock_sm_client.put_secret_value.assert_called_once_with(
        SecretId="prod/db", SecretString='{"db-password": "new", "other": "x"}'
    )


def test_set_valid_creates_missing_secret(s3_vault: S3Vault, mock_sm_client) -> None:
    mock_sm_client.get_secret_value.side_effect = _not_found()

    s3_vault.set("prod/db::db-password", "new")

    mock_sm_client.create_secret.assert_called_once_with(Name="prod/db", SecretString='{"db-password": "new"}')


def test_set_valid_missing_secret_is_not_updated(s3_vault: S3Vault, mock_sm_client) -> None:
    mock_sm_client.get_secret_value.side_effect = _not_found()

    s3_vault.set("prod/db::db-password", "new")

    mock_sm_client.put_secret_value.assert_not_called()


def test_set_invalid_propagates_other_client_errors(s3_vault: S3Vault, mock_sm_client) -> None:
    mock_sm_client.get_secret_value.side_effect = ClientError({"Error": {"Code": "AccessDeniedException"}}, "x")

    with pytest.raises(ClientError):
        s3_vault.set("prod/db::db-password", "new")


def test_set_invalid_other_client_errors_do_not_create_the_secret(s3_vault: S3Vault, mock_sm_client) -> None:
    mock_sm_client.get_secret_value.side_effect = ClientError({"Error": {"Code": "AccessDeniedException"}}, "x")
    with suppress(ClientError):
        s3_vault.set("prod/db::db-password", "new")

    mock_sm_client.create_secret.assert_not_called()


def test_set_invalid_raises_type_error_on_non_object_secret(s3_vault: S3Vault, mock_sm_client) -> None:
    mock_sm_client.get_secret_value.return_value = {"SecretString": "[1]"}

    with pytest.raises(TypeError, match="must be a JSON object"):
        s3_vault.set("prod/db::db-password", "new")
