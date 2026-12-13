"""Shared fixtures for the backend package unit tests."""

from unittest.mock import create_autospec

import pytest
from pytest_mock import MockerFixture

from backend.base import BackendBase
from credentials.azure_credentials import AzureCredentials
from credentials.oci_credentials import OciCredentials
from credentials.s3_credentials import S3Credentials

# --- shared ---


@pytest.fixture
def stub_backend() -> BackendBase:
    """Provide a backend object returned by patched builders.

    Replaces: nothing.
    Kind: stub.
    Behaviour: autospec instance of BackendBase, only used as an identity token.
    Not exercised: real backend behaviour.
    Scope: function (cheap, isolated per test).
    """
    return create_autospec(BackendBase, instance=True, spec_set=True)


@pytest.fixture
def mock_azure_credentials() -> AzureCredentials:
    """Provide Azure credentials whose token credential is a canned mock.

    Replaces: nothing.
    Kind: mock.
    Behaviour: ``get_credential()`` returns an autospec-generated return value.
    Not exercised: Azure default credential chain.
    Scope: function (call counts must not leak between tests).
    """
    return create_autospec(AzureCredentials, instance=True, spec_set=True)


# --- azure_blob_backend ---


@pytest.fixture
def mock_blob_service_client(mocker: MockerFixture):
    """Patch the Azure BlobServiceClient class used by AzureBlobBackend.

    Replaces: backend.azure_blob_backend.BlobServiceClient.
    Kind: mock.
    Behaviour: constructor returns an autospec instance.
    Not exercised: real Azure SDK client.
    Scope: function (call counts must not leak between tests).
    """
    return mocker.patch("backend.azure_blob_backend.BlobServiceClient", autospec=True)


# --- azure_vault_backend ---


@pytest.fixture
def mock_secret_client(mocker: MockerFixture):
    """Patch the Azure SecretClient class used by AzureVaultBackend.

    Replaces: backend.azure_vault_backend.SecretClient.
    Kind: mock.
    Behaviour: constructor returns an autospec instance.
    Not exercised: real Azure Key Vault client.
    Scope: function (call counts must not leak between tests).
    """
    return mocker.patch("backend.azure_vault_backend.SecretClient", autospec=True)


# --- oci_storage_backend ---


@pytest.fixture
def mock_oci_credentials() -> OciCredentials:
    """Provide OCI credentials with canned client config and no signer.

    Replaces: nothing.
    Kind: stub.
    Behaviour: ``to_client_config()`` returns ``{"region": "eu-frankfurt-1"}``, ``to_signer()`` returns None.
    Not exercised: OCI config file and principal resolution.
    Scope: function (tests override the signer).
    """
    credentials = create_autospec(OciCredentials, instance=True, spec_set=True)
    credentials.to_client_config.return_value = {"region": "eu-frankfurt-1"}
    credentials.to_signer.return_value = None
    return credentials


@pytest.fixture
def mock_object_storage_client(mocker: MockerFixture):
    """Patch the OCI ObjectStorageClient class used by OciStorageBackend.

    Replaces: backend.oci_storage_backend.oci.object_storage.ObjectStorageClient.
    Kind: mock.
    Behaviour: constructor returns an autospec instance.
    Not exercised: real OCI SDK client.
    Scope: function (call counts must not leak between tests).
    """
    return mocker.patch(
        "backend.oci_storage_backend.oci.object_storage.ObjectStorageClient",
        autospec=True,
    )


# --- oci_vault_backend ---


@pytest.fixture
def mock_instance_principal_signer(mocker: MockerFixture):
    """Patch the OCI instance principal signer class used by OciVaultBackend.

    Replaces: backend.oci_vault_backend.oci.auth.signers.InstancePrincipalsSecurityTokenSigner.
    Kind: mock.
    Behaviour: constructor returns an autospec instance.
    Not exercised: instance metadata lookups.
    Scope: function (call counts must not leak between tests).
    """
    return mocker.patch(
        "backend.oci_vault_backend.oci.auth.signers.InstancePrincipalsSecurityTokenSigner",
        autospec=True,
    )


@pytest.fixture
def mock_secrets_client(mocker: MockerFixture):
    """Patch the OCI SecretsClient class used by OciVaultBackend.

    Replaces: backend.oci_vault_backend.oci.secrets.SecretsClient.
    Kind: mock.
    Behaviour: constructor returns an autospec instance.
    Not exercised: real OCI SDK client.
    Scope: function (call counts must not leak between tests).
    """
    return mocker.patch("backend.oci_vault_backend.oci.secrets.SecretsClient", autospec=True)


@pytest.fixture
def mock_vaults_client(mocker: MockerFixture):
    """Patch the OCI VaultsClient class used by OciVaultBackend.

    Replaces: backend.oci_vault_backend.oci.vault.VaultsClient.
    Kind: mock.
    Behaviour: constructor returns an autospec instance.
    Not exercised: real OCI SDK client.
    Scope: function (call counts must not leak between tests).
    """
    return mocker.patch("backend.oci_vault_backend.oci.vault.VaultsClient", autospec=True)


# --- s3 credentials (s3_storage_backend, s3_vault_backend) ---


@pytest.fixture
def s3_credentials(monkeypatch: pytest.MonkeyPatch) -> S3Credentials:
    """Provide S3 connection config with small, non-default pool and retry values.

    Replaces: nothing (sets AWS_DEFAULT_REGION through monkeypatch).
    Kind: data.
    Behaviour: region eu-west-3, no endpoint, pool 5, retries 2.
    Not exercised: boto3 default credential chain.
    Scope: function (environment is restored after each test).
    """
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-west-3")
    return S3Credentials(max_pool_connections=5, retry_max_attempts=2)


# --- s3_storage_backend ---


@pytest.fixture
def mock_s3_boto3_client(mocker: MockerFixture):
    """Patch boto3.client as used by S3StorageBackend.

    Replaces: backend.s3_storage_backend.boto3.client.
    Kind: mock.
    Behaviour: returns a MagicMock client.
    Not exercised: real boto3 client creation.
    Scope: function (call counts must not leak between tests).
    """
    return mocker.patch("backend.s3_storage_backend.boto3.client", autospec=True)


@pytest.fixture
def mock_s3_config(mocker: MockerFixture):
    """Patch botocore Config as used by S3StorageBackend.

    Replaces: backend.s3_storage_backend.Config.
    Kind: mock.
    Behaviour: constructor returns an autospec instance.
    Not exercised: botocore Config validation.
    Scope: function (call counts must not leak between tests).
    """
    return mocker.patch("backend.s3_storage_backend.Config", autospec=True)


# --- s3_vault_backend ---


@pytest.fixture
def mock_vault_boto3_client(mocker: MockerFixture):
    """Patch boto3.client as used by S3VaultBackend.

    Replaces: backend.s3_vault_backend.boto3.client.
    Kind: mock.
    Behaviour: returns a MagicMock client.
    Not exercised: real boto3 client creation.
    Scope: function (call counts must not leak between tests).
    """
    return mocker.patch("backend.s3_vault_backend.boto3.client", autospec=True)


@pytest.fixture
def mock_vault_config(mocker: MockerFixture):
    """Patch botocore Config as used by S3VaultBackend.

    Replaces: backend.s3_vault_backend.Config.
    Kind: mock.
    Behaviour: constructor returns an autospec instance.
    Not exercised: botocore Config validation.
    Scope: function (call counts must not leak between tests).
    """
    return mocker.patch("backend.s3_vault_backend.Config", autospec=True)


# --- hashicorp_vault_backend ---


@pytest.fixture
def mock_hvac_client(mocker: MockerFixture):
    """Patch the hvac Client class used by HashicorpVaultBackend.

    Replaces: backend.hashicorp_vault_backend.hvac.Client.
    Kind: mock.
    Behaviour: constructor returns an autospec instance.
    Not exercised: real Vault HTTP client.
    Scope: function (call counts must not leak between tests).
    """
    return mocker.patch("backend.hashicorp_vault_backend.hvac.Client", autospec=True)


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


# --- factory ---


@pytest.fixture
def mock_factory_method(mocker: MockerFixture, stub_backend: BackendBase):
    """Patch factory_method as used by backend.factory.

    Replaces: backend.factory.factory_method.
    Kind: mock.
    Behaviour: returns ``stub_backend``.
    Not exercised: dynamic class loading.
    Scope: function (call counts must not leak between tests).
    """
    return mocker.patch("backend.factory.factory_method", autospec=True, return_value=stub_backend)


@pytest.fixture
def mock_add_backend(mocker: MockerFixture, stub_backend: BackendBase):
    """Patch add_backend as used by the add_*_backend helpers.

    Replaces: backend.factory.add_backend.
    Kind: mock.
    Behaviour: returns ``stub_backend``.
    Not exercised: dynamic backend construction.
    Scope: function (call counts must not leak between tests).
    """
    return mocker.patch("backend.factory.add_backend", autospec=True, return_value=stub_backend)


@pytest.fixture
def mock_s3_credentials_cls(mocker: MockerFixture):
    """Patch the S3Credentials class imported by add_s3_storage_backend.

    Replaces: credentials.s3_credentials.S3Credentials.
    Kind: mock.
    Behaviour: constructor returns an autospec instance.
    Not exercised: environment-driven settings loading.
    Scope: function (call counts must not leak between tests).
    """
    return mocker.patch("credentials.s3_credentials.S3Credentials", autospec=True)


@pytest.fixture
def mock_azure_credentials_cls(mocker: MockerFixture):
    """Patch the AzureCredentials class imported by add_azure_blob_backend.

    Replaces: credentials.azure_credentials.AzureCredentials.
    Kind: mock.
    Behaviour: constructor returns an autospec instance.
    Not exercised: environment-driven settings loading.
    Scope: function (call counts must not leak between tests).
    """
    return mocker.patch("credentials.azure_credentials.AzureCredentials", autospec=True)


@pytest.fixture
def mock_oci_credentials_cls(mocker: MockerFixture):
    """Patch the OciCredentials class imported by add_oci_storage_backend.

    Replaces: credentials.oci_credentials.OciCredentials.
    Kind: mock.
    Behaviour: constructor returns an autospec instance.
    Not exercised: environment-driven settings loading.
    Scope: function (call counts must not leak between tests).
    """
    return mocker.patch("credentials.oci_credentials.OciCredentials", autospec=True)


@pytest.fixture
def mock_factory_function(mocker: MockerFixture, stub_backend: BackendBase):
    """Patch factory_function as used by add_builtin_backend.

    Replaces: backend.factory.factory_function.
    Kind: mock.
    Behaviour: returns a builder callable that returns ``stub_backend``.
    Not exercised: dynamic attribute lookup.
    Scope: function (call counts must not leak between tests).
    """
    builder = mocker.create_autospec(lambda **kwargs: stub_backend, return_value=stub_backend)
    patched = mocker.patch("backend.factory.factory_function", autospec=True, return_value=builder)
    patched.builder = builder
    return patched
