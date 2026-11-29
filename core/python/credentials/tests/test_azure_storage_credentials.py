"""Tests for credentials.azure_storage_credentials module."""

from unittest.mock import NonCallableMock

import pytest
from pytest_mock import MockerFixture

from credentials.azure_storage_credentials import AzureStorageCredentials
from utils.utils_for_unit_tests import compare


@pytest.fixture
def mock_client_secret(mocker: MockerFixture) -> NonCallableMock:
    """Patch ``AzureClientSecretCredentials`` as used by ``credentials.azure_storage_credentials``.

    Replaces: credentials.azure_storage_credentials.AzureClientSecretCredentials.
    Kind: mock.
    Behaviour: the nested instance reports ``["AZURE_TENANT_ID"]`` missing and returns canned kwargs.
    Not exercised: the real environment-backed client-secret credentials.
    Scope: function (fresh call history per test).
    """
    mock = mocker.patch("credentials.azure_storage_credentials.AzureClientSecretCredentials", autospec=True)
    mock.return_value.missing_env_vars.return_value = ["AZURE_TENANT_ID"]
    mock.return_value.client_secret_kwargs.return_value = {"tenant_id": "t"}
    return mock


def test_credentialtype_valid_defaults_to_default_azure(mock_client_secret: NonCallableMock) -> None:
    """Test credential_type defaults to default_azure."""
    assert compare("eq", AzureStorageCredentials().credential_type, "default_azure")


def test_credentialtype_valid_read_from_bundle_env(
    mock_client_secret: NonCallableMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test credential_type is read from BUNDLE_CREDENTIAL_TYPE."""
    monkeypatch.setenv("BUNDLE_CREDENTIAL_TYPE", "client_secret")

    assert compare("eq", AzureStorageCredentials().credential_type, "client_secret")


def test_credentialtype_invalid_unknown_value(mock_client_secret: NonCallableMock) -> None:
    """Test an unknown credential_type is rejected."""
    with pytest.raises(ValueError, match="credential_type"):
        AzureStorageCredentials(credential_type="other")


def test_modelpostinit_valid_builds_client_secret(mock_client_secret: NonCallableMock) -> None:
    """Test the nested client-secret credentials are built without argument."""
    AzureStorageCredentials()

    mock_client_secret.assert_called_once_with()


@pytest.mark.parametrize(
    ("credential_type", "expected"),
    [
        pytest.param("default_azure", [], id="default-azure"),
        pytest.param("client_secret", ["AZURE_TENANT_ID"], id="client-secret"),
    ],
)
def test_missingenvvars_valid_depends_on_type(
    mock_client_secret: NonCallableMock, credential_type: str, expected: list[str]
) -> None:
    """Test missing variables come from the nested credentials only for client_secret."""
    assert compare("eq", AzureStorageCredentials(credential_type=credential_type).missing_env_vars(), expected)


def test_clientsecretkwargs_valid_delegates_to_nested(mock_client_secret: NonCallableMock) -> None:
    """Test client_secret_kwargs returns the nested credentials kwargs."""
    assert compare("eq", AzureStorageCredentials().client_secret_kwargs(), {"tenant_id": "t"})
