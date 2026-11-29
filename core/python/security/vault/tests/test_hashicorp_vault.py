"""Tests for security.vault.hashicorp_vault."""

from contextlib import suppress

import pytest
from hvac.exceptions import Forbidden
from unittest.mock import NonCallableMagicMock

from security.vault.hashicorp_vault import HashicorpVault
from utils.utils_for_unit_tests import compare


@pytest.fixture
def mock_hvac_client(mock_backend):
    """Provide an hvac client mock served by ``mock_backend``.

    Replaces: nothing (duck-typed ``hvac.Client`` with a ``secrets`` attribute).
    Kind: mock.
    Behaviour: ``secrets.kv.v2.read_secret_version`` returns a KV v2 response with
        ``db-password`` = ``"super-secret"`` and ``port`` = ``5432``.
    Not exercised: the Vault HTTP API.
    Scope: function.
    """
    client = NonCallableMagicMock(spec_set=["secrets"])
    client.secrets.kv.v2.read_secret_version.return_value = {
        "data": {"data": {"db-password": "super-secret", "port": 5432}, "metadata": {"version": 3}},
    }
    mock_backend.get_client.return_value = client
    return client


@pytest.fixture
def vault(mock_backend, mock_hvac_client) -> HashicorpVault:
    """Provide a HashicorpVault on ``mock_backend``.

    Replaces: nothing.
    Kind: data.
    Behaviour: real vault wired to the mocked backend and client.
    Not exercised: backend construction.
    Scope: function.
    """
    return HashicorpVault(backend=mock_backend)


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        pytest.param("secret/kbot/global::db-password", "super-secret", id="string"),
        pytest.param("secret/kbot/global::port", "5432", id="non-string-json-encoded"),
    ],
)
def test_get_valid_returns_field_of_kv_v2_secret(vault: HashicorpVault, key: str, expected: str) -> None:
    assert compare("eq", vault.get(key), expected)


@pytest.mark.parametrize(
    ("key", "mount_point", "secret_path"),
    [
        ("secret/kbot/global::db-password", "secret", "kbot/global"),
        ("kv/kbot/site-a/db::db-password", "kv", "kbot/site-a/db"),
    ],
)
def test_get_valid_reads_secret_at_mount_point(
    vault: HashicorpVault, mock_hvac_client, key: str, mount_point: str, secret_path: str
) -> None:
    vault.get(key)

    mock_hvac_client.secrets.kv.v2.read_secret_version.assert_called_once_with(
        path=secret_path, mount_point=mount_point, raise_on_deleted_version=True
    )


def test_get_invalid_raises_runtime_error_on_missing_field(vault: HashicorpVault) -> None:
    with pytest.raises(RuntimeError, match="'unknown' not found"):
        vault.get("secret/kbot/global::unknown")


@pytest.mark.parametrize(
    "key",
    ["no-separator", "secret/kbot/global::", "secret::db-password", "secret/::db-password", "/kbot::db-password"],
)
def test_get_invalid_raises_value_error_on_malformed_key(vault: HashicorpVault, key: str) -> None:
    with pytest.raises(ValueError, match="Invalid"):
        vault.get(key)


def test_get_invalid_malformed_key_does_not_query_vault(vault: HashicorpVault, mock_hvac_client) -> None:
    with suppress(ValueError):
        vault.get("secret::db-password")

    mock_hvac_client.secrets.kv.v2.read_secret_version.assert_not_called()


def test_get_invalid_propagates_vault_errors(vault: HashicorpVault, mock_hvac_client) -> None:
    mock_hvac_client.secrets.kv.v2.read_secret_version.side_effect = Forbidden("permission denied")

    with pytest.raises(Forbidden):
        vault.get("secret/kbot/site-b::db-password")


def test_get_invalid_raises_runtime_error_without_client(mock_backend) -> None:
    mock_backend.get_client.return_value = None

    with pytest.raises(RuntimeError, match="HashiCorp Vault client unavailable"):
        HashicorpVault(backend=mock_backend).get("secret/kbot/global::db-password")


def test_set_invalid_raises_not_implemented(vault: HashicorpVault) -> None:
    with pytest.raises(NotImplementedError, match="read-only"):
        vault.set("secret/kbot/global::db-password", "new")
