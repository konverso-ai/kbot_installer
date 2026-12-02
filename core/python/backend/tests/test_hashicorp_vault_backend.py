"""Tests for hashicorp_vault_backend module."""

import contextlib

import pytest

from backend.hashicorp_vault_backend import HashicorpVaultBackend
from credentials.hashicorp_credentials import HashicorpCredentials
from utils.utils_for_unit_tests import compare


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
