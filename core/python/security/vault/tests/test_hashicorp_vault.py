"""Tests for security.vault.hashicorp_vault."""

from contextlib import suppress

import pytest
from hvac.exceptions import Forbidden

from security.vault.hashicorp_vault import HashicorpVault
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        pytest.param("secret/kbot/global::db-password", "super-secret", id="string"),
        pytest.param("secret/kbot/global::port", "5432", id="non-string-json-encoded"),
    ],
)
def test_get_valid_returns_field_of_kv_v2_secret(hashicorp_vault: HashicorpVault, key: str, expected: str) -> None:
    assert compare("eq", hashicorp_vault.get(key), expected)


@pytest.mark.parametrize(
    ("key", "mount_point", "secret_path"),
    [
        ("secret/kbot/global::db-password", "secret", "kbot/global"),
        ("kv/kbot/site-a/db::db-password", "kv", "kbot/site-a/db"),
    ],
)
def test_get_valid_reads_secret_at_mount_point(
    hashicorp_vault: HashicorpVault, mock_hvac_client, key: str, mount_point: str, secret_path: str
) -> None:
    hashicorp_vault.get(key)

    mock_hvac_client.secrets.kv.v2.read_secret_version.assert_called_once_with(
        path=secret_path, mount_point=mount_point, raise_on_deleted_version=True
    )


def test_get_invalid_raises_runtime_error_on_missing_field(hashicorp_vault: HashicorpVault) -> None:
    with pytest.raises(RuntimeError, match="'unknown' not found"):
        hashicorp_vault.get("secret/kbot/global::unknown")


@pytest.mark.parametrize(
    "key",
    ["no-separator", "secret/kbot/global::", "secret::db-password", "secret/::db-password", "/kbot::db-password"],
)
def test_get_invalid_raises_value_error_on_malformed_key(hashicorp_vault: HashicorpVault, key: str) -> None:
    with pytest.raises(ValueError, match="Invalid"):
        hashicorp_vault.get(key)


def test_get_invalid_malformed_key_does_not_query_vault(hashicorp_vault: HashicorpVault, mock_hvac_client) -> None:
    with suppress(ValueError):
        hashicorp_vault.get("secret::db-password")

    mock_hvac_client.secrets.kv.v2.read_secret_version.assert_not_called()


def test_get_invalid_propagates_vault_errors(hashicorp_vault: HashicorpVault, mock_hvac_client) -> None:
    mock_hvac_client.secrets.kv.v2.read_secret_version.side_effect = Forbidden("permission denied")

    with pytest.raises(Forbidden):
        hashicorp_vault.get("secret/kbot/site-b::db-password")


def test_get_invalid_raises_runtime_error_without_client(mock_backend) -> None:
    mock_backend.get_client.return_value = None

    with pytest.raises(RuntimeError, match="HashiCorp Vault client unavailable"):
        HashicorpVault(backend=mock_backend).get("secret/kbot/global::db-password")


def test_set_invalid_raises_not_implemented(hashicorp_vault: HashicorpVault) -> None:
    with pytest.raises(NotImplementedError, match="read-only"):
        hashicorp_vault.set("secret/kbot/global::db-password", "new")
