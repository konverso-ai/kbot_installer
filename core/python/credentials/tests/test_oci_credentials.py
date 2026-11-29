"""Tests for credentials.oci_credentials module."""

from unittest.mock import NonCallableMock

import pytest
from pydantic import ValidationError
from pytest_mock import MockerFixture

from credentials.oci_credentials import OciCredentials
from utils.utils_for_unit_tests import compare


@pytest.fixture
def mock_oci(mocker: MockerFixture) -> NonCallableMock:
    """Patch the ``oci`` SDK as used by ``credentials.oci_credentials``.

    Replaces: credentials.oci_credentials.oci.
    Kind: mock.
    Behaviour: the config file holds ``{"user": "u"}``; signers are autospec'd return values.
    Not exercised: the real OCI config parsing and principal signers.
    Scope: function (fresh call history per test).
    """
    mock = mocker.patch("credentials.oci_credentials.oci", autospec=True)
    mock.config.from_file.return_value = {"user": "u"}
    return mock


@pytest.mark.parametrize(
    ("attribute", "expected"),
    [
        pytest.param("region", None, id="region"),
        pytest.param("config_profile", "DEFAULT", id="profile"),
        pytest.param("auth_method", "config_file", id="auth-method"),
    ],
)
def test_ocicredentials_valid_defaults(attribute: str, expected: object) -> None:
    """Test the default connection settings."""
    assert compare("eq", getattr(OciCredentials(), attribute), expected)


def test_ocicredentials_invalid_unknown_auth_method(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test an unknown OCI_AUTH_METHOD is rejected."""
    monkeypatch.setenv("OCI_AUTH_METHOD", "bogus")

    with pytest.raises(ValidationError):
        OciCredentials()


def test_missingenvvars_valid_returns_empty() -> None:
    """Test no environment variable is required."""
    assert compare("eq", OciCredentials().missing_env_vars(), [])


def test_storagekwargs_valid_returns_empty() -> None:
    """Test no storage kwargs are added."""
    assert compare("eq", OciCredentials().storage_kwargs(), {})


def test_toclientconfig_valid_loads_config_file(mock_oci: NonCallableMock) -> None:
    """Test config_file authentication returns the loaded config."""
    assert compare("eq", OciCredentials().to_client_config(), {"user": "u"})


def test_toclientconfig_valid_uses_profile(mock_oci: NonCallableMock, monkeypatch: pytest.MonkeyPatch) -> None:
    """Test the configured profile is loaded."""
    monkeypatch.setenv("OCI_CONFIG_PROFILE", "prod")

    OciCredentials().to_client_config()

    mock_oci.config.from_file.assert_called_once_with(profile_name="prod")


def test_toclientconfig_valid_region_overrides_config(
    mock_oci: NonCallableMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test an explicit region overrides the file config."""
    monkeypatch.setenv("OCI_REGION", "eu-paris-1")

    assert compare("eq", OciCredentials().to_client_config(), {"user": "u", "region": "eu-paris-1"})


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        pytest.param({"OCI_AUTH_METHOD": "instance_principal"}, {}, id="instance"),
        pytest.param({"OCI_AUTH_METHOD": "resource_principal"}, {}, id="resource"),
        pytest.param(
            {"OCI_AUTH_METHOD": "instance_principal", "OCI_REGION": "r"},
            {"region": "r"},
            id="principal-region",
        ),
    ],
)
def test_toclientconfig_valid_principal_skips_config_file(
    mock_oci: NonCallableMock, kwargs: dict[str, str], expected: dict[str, str]
) -> None:
    """Test principal authentication does not read the config file."""
    assert compare("eq", OciCredentials(**kwargs).to_client_config(), expected)


def test_tosigner_valid_config_file_returns_none(mock_oci: NonCallableMock) -> None:
    """Test config_file authentication has no signer."""
    assert compare("is", OciCredentials().to_signer(), None)


def test_tosigner_valid_instance_principal(mock_oci: NonCallableMock) -> None:
    """Test instance_principal returns the instance principals signer."""
    signer = OciCredentials(OCI_AUTH_METHOD="instance_principal").to_signer()

    assert compare("is", signer, mock_oci.auth.signers.InstancePrincipalsSecurityTokenSigner.return_value)


def test_tosigner_valid_resource_principal(mock_oci: NonCallableMock) -> None:
    """Test resource_principal returns the resource principals signer."""
    signer = OciCredentials(OCI_AUTH_METHOD="resource_principal").to_signer()

    assert compare("is", signer, mock_oci.auth.signers.get_resource_principals_signer.return_value)
