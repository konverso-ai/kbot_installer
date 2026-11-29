"""Shared fixtures of the ``security.vault`` unit tests."""

import pytest

from oci.secrets import SecretsClient
from oci.vault import VaultsClient

from backend.base import BackendBase
from backend.oci_vault_backend import OciVaultBackend
from security.vault.base import VaultBase


# --- base / secret_vault / registry ---
@pytest.fixture
def mock_vault(mocker):
    """Provide a vault mock.

    Replaces: nothing (autospec of ``security.vault.base.VaultBase``).
    Kind: mock.
    Behaviour: ``get`` returns ``"super-secret"``.
    Not exercised: real provider lookups.
    Scope: function.
    """
    vault = mocker.create_autospec(VaultBase, instance=True, spec_set=True)
    vault.get.return_value = "super-secret"
    return vault


# --- azure_vault / hashicorp_vault / s3_vault / oci_vault ---
@pytest.fixture
def mock_backend(mocker):
    """Provide a backend mock.

    Replaces: nothing (autospec of ``backend.base.BackendBase``).
    Kind: mock.
    Behaviour: ``get_client`` returns a ``MagicMock`` until the test sets ``return_value``.
    Not exercised: the real backends (credentials, network clients).
    Scope: function.
    """
    return mocker.create_autospec(BackendBase, instance=True, spec_set=True)


@pytest.fixture
def mock_oci_backend(mocker):
    """Provide an OCI Vault backend mock.

    Replaces: nothing (autospec of ``backend.oci_vault_backend.OciVaultBackend``).
    Kind: mock.
    Behaviour: ``get_client`` returns ``mock_oci_client``; ``get_vaults_client`` returns a mock ``VaultsClient``.
    Not exercised: OCI authentication and network calls.
    Scope: function.
    """
    backend = mocker.create_autospec(OciVaultBackend, instance=True, spec_set=True)
    backend.get_client.return_value = mocker.create_autospec(SecretsClient, instance=True, spec_set=True)
    backend.get_vaults_client.return_value = mocker.create_autospec(VaultsClient, instance=True, spec_set=True)
    return backend


@pytest.fixture
def mock_oci_client(mock_oci_backend):
    """Provide the OCI ``SecretsClient`` mock served by ``mock_oci_backend``.

    Replaces: nothing (autospec of ``oci.secrets.SecretsClient``).
    Kind: mock.
    Behaviour: ``get_secret_bundle`` returns a ``MagicMock`` until the test sets ``return_value``.
    Not exercised: OCI network calls.
    Scope: function.
    """
    return mock_oci_backend.get_client.return_value


# --- factory ---
@pytest.fixture
def mock_add_backend(mocker):
    """Replace the backend factory used by the vault helpers.

    Replaces: ``backend.factory.add_backend`` (imported inside each helper).
    Kind: mock.
    Behaviour: returns a canned ``BackendBase`` mock.
    Not exercised: backend loading and construction.
    Scope: function.
    """
    mock = mocker.patch("backend.factory.add_backend", autospec=True)
    mock.return_value = mocker.create_autospec(BackendBase, instance=True, spec_set=True)
    return mock


@pytest.fixture
def mock_add_vault(mocker, mock_vault):
    """Replace ``add_vault`` where the other helpers of ``security.vault.factory`` use it.

    Replaces: ``security.vault.factory.add_vault``.
    Kind: mock.
    Behaviour: returns ``mock_vault``.
    Not exercised: vault class loading.
    Scope: function.
    """
    mock = mocker.patch("security.vault.factory.add_vault", autospec=True)
    mock.return_value = mock_vault
    return mock
