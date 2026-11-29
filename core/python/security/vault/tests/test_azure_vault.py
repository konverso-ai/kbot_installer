"""Tests for security.vault.azure_vault."""

import pytest
from azure.keyvault.secrets import SecretClient

from security.vault.azure_vault import AzureVault
from utils.utils_for_unit_tests import compare


@pytest.fixture
def mock_clients(mocker) -> dict:
    """Provide the per-Key-Vault ``SecretClient`` mocks served by ``mock_backend_factory``.

    Replaces: nothing (autospec of ``azure.keyvault.secrets.SecretClient``).
    Kind: mock.
    Behaviour: dict filled on demand, one autospec client per Key Vault name.
    Not exercised: Azure network calls.
    Scope: function.
    """

    class _Clients(dict):
        def __missing__(self, vault_name: str):
            self[vault_name] = mocker.create_autospec(SecretClient, instance=True, spec_set=True)
            return self[vault_name]

    return _Clients()


@pytest.fixture
def mock_backend_factory(mocker, mock_backend, mock_clients):
    """Provide the backend factory injected in ``AzureVault``.

    Replaces: nothing (autospec of a ``Callable[[str], BackendBase]``).
    Kind: mock.
    Behaviour: returns ``mock_backend`` whose ``get_client`` answers with the client of the requested Key Vault.
    Not exercised: real backend construction.
    Scope: function.
    """

    def build(vault_name: str):
        mock_backend.get_client.return_value = mock_clients[vault_name]
        return mock_backend

    return mocker.create_autospec(lambda vault_name: None, side_effect=build)


@pytest.fixture
def vault(mock_backend_factory) -> AzureVault:
    """Provide an AzureVault on ``mock_backend_factory``.

    Replaces: nothing.
    Kind: data.
    Behaviour: real vault wired to the mocked factory.
    Not exercised: backend construction.
    Scope: function.
    """
    return AzureVault(backend_factory=mock_backend_factory)


def test_get_valid_returns_secret_value(vault: AzureVault, mock_clients) -> None:
    mock_clients["my-vault"].get_secret.return_value.value = "super-secret"

    assert compare("eq", vault.get("my-vault::db-password"), "super-secret")


def test_get_valid_reads_the_secret_named_in_the_key(vault: AzureVault, mock_clients) -> None:
    vault.get("my-vault::db-password")

    mock_clients["my-vault"].get_secret.assert_called_once_with("db-password")


def test_get_valid_routes_key_to_its_own_key_vault(vault: AzureVault, mock_clients) -> None:
    mock_clients["vault-a"].get_secret.return_value.value = "a-secret"
    mock_clients["vault-b"].get_secret.return_value.value = "b-secret"

    assert compare("eq", vault.get("vault-b::s"), "b-secret")


def test_get_valid_builds_one_backend_per_key_vault(vault: AzureVault, mock_backend_factory) -> None:
    list(map(vault.get, ("vault-a::one", "vault-a::two", "vault-b::one")))

    assert compare("eq", mock_backend_factory.call_count, 2)


def test_get_invalid_raises_value_error_on_malformed_key(vault: AzureVault) -> None:
    with pytest.raises(ValueError, match="Invalid vault key"):
        vault.get("no-separator")


def test_get_invalid_raises_runtime_error_without_client(vault: AzureVault, mock_backend) -> None:
    mock_backend.get_client.side_effect = lambda: None

    with pytest.raises(RuntimeError, match="Azure Key Vault client unavailable"):
        vault.get("my-vault::db-password")


def test_get_invalid_raises_runtime_error_when_secret_has_no_value(vault: AzureVault, mock_clients) -> None:
    mock_clients["my-vault"].get_secret.return_value.value = None

    with pytest.raises(RuntimeError, match="has no value"):
        vault.get("my-vault::db-password")


def test_set_valid_stores_secret_in_named_key_vault(vault: AzureVault, mock_clients) -> None:
    vault.set("my-vault::token", "value")

    mock_clients["my-vault"].set_secret.assert_called_once_with("token", "value")


def test_set_invalid_raises_value_error_on_malformed_key(vault: AzureVault) -> None:
    with pytest.raises(ValueError, match="Invalid vault key"):
        vault.set("no-separator", "value")
