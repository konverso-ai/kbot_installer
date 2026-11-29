"""Shared fixtures of the ``security.vault`` unit tests."""

import base64
import threading
from unittest.mock import NonCallableMagicMock

import pytest
from azure.keyvault.secrets import SecretClient
from oci.secrets import SecretsClient
from oci.vault import VaultsClient

from backend.base import BackendBase
from backend.oci_vault_backend import OciVaultBackend
from security.vault import factory
from security.vault import registry as registry_module
from security.vault.azure_vault import AzureVault
from security.vault.base import VaultBase
from security.vault.hashicorp_vault import HashicorpVault
from security.vault.oci_vault import OciVault
from security.vault.registry import VaultRegistry
from security.vault.s3_vault import S3Vault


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


# --- azure_vault ---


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
def azure_vault(mock_backend_factory) -> AzureVault:
    """Provide an AzureVault on ``mock_backend_factory``.

    Replaces: nothing.
    Kind: data.
    Behaviour: real vault wired to the mocked factory.
    Not exercised: backend construction.
    Scope: function.
    """
    return AzureVault(backend_factory=mock_backend_factory)


# --- hashicorp_vault ---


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
def hashicorp_vault(mock_backend, mock_hvac_client) -> HashicorpVault:
    """Provide a HashicorpVault on ``mock_backend``.

    Replaces: nothing.
    Kind: data.
    Behaviour: real vault wired to the mocked backend and client.
    Not exercised: backend construction.
    Scope: function.
    """
    return HashicorpVault(backend=mock_backend)


# --- s3_vault ---


@pytest.fixture
def mock_sm_client(mock_backend):
    """Provide an AWS Secrets Manager client mock served by ``mock_backend``.

    Replaces: nothing (duck-typed ``SecretsManagerClient``).
    Kind: mock.
    Behaviour: methods return ``MagicMock`` until the test configures them.
    Not exercised: AWS network calls.
    Scope: function.
    """
    client = NonCallableMagicMock(spec_set=["get_secret_value", "create_secret", "put_secret_value"])
    mock_backend.get_client.return_value = client
    return client


@pytest.fixture
def s3_vault(mock_backend, mock_sm_client) -> S3Vault:
    """Provide an S3Vault on ``mock_backend``.

    Replaces: nothing.
    Kind: data.
    Behaviour: real vault wired to the mocked backend and client.
    Not exercised: backend construction.
    Scope: function.
    """
    return S3Vault(backend=mock_backend)


# --- oci_vault ---


@pytest.fixture
def oci_vault(mock_oci_backend, mock_oci_client) -> OciVault:
    """Provide an OciVault on ``mock_oci_backend`` serving a JSON secret.

    Replaces: nothing.
    Kind: data.
    Behaviour: the secret bundle holds ``{"db-password": "super-secret"}``; no alias resolver.
    Not exercised: backend construction.
    Scope: function.
    """
    bundle = mock_oci_client.get_secret_bundle.return_value
    bundle.data.secret_bundle_content.content = base64.b64encode(b'{"db-password": "super-secret"}').decode("ascii")
    return OciVault(backend=mock_oci_backend)


# --- factory ---


@pytest.fixture
def mock_factory_method(mocker, mock_vault):
    """Replace the generic class loader used by ``add_vault``.

    Replaces: ``security.vault.factory.factory_method``.
    Kind: mock.
    Behaviour: returns ``mock_vault``.
    Not exercised: dynamic import of the vault class.
    Scope: function.
    """
    mock = mocker.patch("security.vault.factory.factory_method", autospec=True)
    mock.return_value = mock_vault
    return mock


@pytest.fixture
def azure_backend_factory(mocker, mock_add_vault, mock_add_backend):
    """Provide the ``backend_factory`` closure that ``add_azure_vault`` gives to the vault.

    Replaces: ``credentials.azure_credentials.AzureCredentials``, ``backend.factory.add_backend``,
        ``security.vault.factory.add_vault``.
    Kind: mock.
    Behaviour: ``add_azure_vault`` is called once; the closure it passed to ``add_vault`` is returned.
    Not exercised: Azure authentication.
    Scope: function.
    """
    mocker.patch("credentials.azure_credentials.AzureCredentials", autospec=True)
    factory.add_azure_vault()
    return mock_add_vault.call_args.kwargs["backend_factory"]


@pytest.fixture
def mock_factory_function(mocker):
    """Replace the attribute loader used by ``add_builtin_vault``.

    Replaces: ``security.vault.factory.factory_function``.
    Kind: mock.
    Behaviour: returns a builder mock whose result is the string ``"built"``.
    Not exercised: module attribute lookup.
    Scope: function.
    """
    mock = mocker.patch("security.vault.factory.factory_function", autospec=True)
    mock.return_value = mocker.create_autospec(lambda **kwargs: None, return_value="built")
    return mock


# --- registry ---


@pytest.fixture(autouse=True)
def _fresh_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    """Give every test its own registry singleton.

    Replaces: ``security.vault.registry.VaultRegistry._instance``.
    Kind: stub.
    Behaviour: the singleton is reset before the test and restored after it.
    Not exercised: sharing the registry between tests.
    Scope: function.
    """
    monkeypatch.setattr(VaultRegistry, "_instance", None)


@pytest.fixture
def mock_builder(mocker, mock_vault):
    """Replace the ``OCIVAULT`` builder of the registry.

    Replaces: ``security.vault.registry._BUILDERS["OCIVAULT"]``.
    Kind: mock.
    Behaviour: returns ``mock_vault``.
    Not exercised: the real vault builders.
    Scope: function.
    """
    builder = mocker.create_autospec(lambda **_kwargs: None, return_value=mock_vault)
    mocker.patch.dict(registry_module._BUILDERS, {"OCIVAULT": builder})
    return builder


@pytest.fixture
def failed_once_registry(mocker, mock_vault):
    """Provide a registry whose first ``AZUREKEYVAULT`` build already failed.

    Replaces: ``security.vault.registry._BUILDERS["AZUREKEYVAULT"]``.
    Kind: mock.
    Behaviour: the builder raises ``RuntimeError("boom")`` once (already consumed), then returns ``mock_vault``.
    Not exercised: the real Azure builder.
    Scope: function.
    """
    builder = mocker.create_autospec(lambda: None, side_effect=[RuntimeError("boom"), mock_vault])
    mocker.patch.dict(registry_module._BUILDERS, {"AZUREKEYVAULT": builder})
    registry = VaultRegistry()
    with pytest.raises(RuntimeError, match="boom"):
        registry.get("AZUREKEYVAULT")
    return registry


@pytest.fixture
def concurrent_get(mock_builder, mock_vault):
    """Run two concurrent first requests of ``OCIVAULT`` while its build is blocked.

    Replaces: ``security.vault.registry._BUILDERS["OCIVAULT"]`` (via ``mock_builder``).
    Kind: fake.
    Behaviour: the builder blocks until the second request has reached it; returns the results of both.
    Not exercised: the lock of other vault names.
    Scope: function.
    """
    building, release = threading.Event(), threading.Event()

    def slow_builder(**_kwargs):
        building.set()
        release.wait(timeout=5)
        return mock_vault

    mock_builder.side_effect = slow_builder
    results = []
    registry = VaultRegistry()
    first = threading.Thread(target=lambda: results.append(registry.get("OCIVAULT")))
    second = threading.Thread(target=lambda: results.append(registry.get("OCIVAULT")))
    first.start()
    building.wait(timeout=5)
    second.start()
    second.join(timeout=0.2)
    release.set()
    first.join()
    second.join()
    return results
