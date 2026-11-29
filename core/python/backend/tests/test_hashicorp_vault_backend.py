"""Tests for hashicorp_vault_backend module."""

import contextlib

import pytest

from backend.hashicorp_vault_backend import HashicorpVaultBackend
from credentials.hashicorp_credentials import HashicorpCredentials
from utils.utils_for_unit_tests import compare


@pytest.fixture
def vault_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set the Vault address and token environment variables.

    Replaces: nothing (sets VAULT_ADDR and VAULT_TOKEN through monkeypatch).
    Kind: data.
    Behaviour: HashicorpCredentials() resolves a full address and token.
    Not exercised: real Vault server.
    Scope: function (environment is restored after each test).
    """
    monkeypatch.setenv("VAULT_ADDR", "https://vault.example.com:8200")
    monkeypatch.setenv("VAULT_TOKEN", "s.token")


@pytest.fixture
def no_vault_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove the Vault address and token environment variables.

    Replaces: nothing (deletes VAULT_ADDR and VAULT_TOKEN through monkeypatch).
    Kind: data.
    Behaviour: HashicorpCredentials() has no address and no token.
    Not exercised: real Vault server.
    Scope: function (environment is restored after each test).
    """
    monkeypatch.delenv("VAULT_ADDR", raising=False)
    monkeypatch.delenv("VAULT_TOKEN", raising=False)


def test_hashicorpvaultbackend_valid_builds_client_from_address_and_token(
    vault_env, mock_hvac_client
) -> None:
    """Test the hvac client receives the address and token."""
    HashicorpVaultBackend(HashicorpCredentials())

    mock_hvac_client.assert_called_once_with(url="https://vault.example.com:8200", token="s.token")


def test_get_client_valid_returns_built_client(vault_env, mock_hvac_client) -> None:
    """Test get_client returns the hvac client built at construction."""
    backend = HashicorpVaultBackend(HashicorpCredentials())

    assert compare("is", backend.get_client(), mock_hvac_client.return_value)


def test_hashicorpvaultbackend_invalid_raises_runtime_error_on_missing_env_vars(
    no_vault_env, mock_hvac_client
) -> None:
    """Test construction without address and token raises RuntimeError naming both variables."""
    with pytest.raises(RuntimeError, match="VAULT_ADDR, VAULT_TOKEN"):
        HashicorpVaultBackend(HashicorpCredentials())


def test_hashicorpvaultbackend_invalid_does_not_build_client_on_missing_env_vars(
    no_vault_env, mock_hvac_client
) -> None:
    """Test no hvac client is built when the environment is incomplete."""
    with contextlib.suppress(RuntimeError):
        HashicorpVaultBackend(HashicorpCredentials())

    mock_hvac_client.assert_not_called()
