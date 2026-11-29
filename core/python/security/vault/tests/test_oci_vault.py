"""Tests for security.vault.oci_vault."""

import base64
from contextlib import suppress

import pytest
from oci.vault.models import Base64SecretContentDetails, UpdateSecretDetails

from security.vault.oci_vault import OciVault
from utils.utils_for_unit_tests import compare

SECRET_OCID = "ocid1.vaultsecret.oc1..xxx"


def _set_secret(client, content: bytes) -> None:
    """Make ``client.get_secret_bundle`` return a bundle holding ``content``."""
    bundle = client.get_secret_bundle.return_value
    bundle.data.secret_bundle_content.content = base64.b64encode(content).decode("ascii")


@pytest.fixture
def vault(mock_oci_backend, mock_oci_client) -> OciVault:
    """Provide an OciVault on ``mock_oci_backend`` serving a JSON secret.

    Replaces: nothing.
    Kind: data.
    Behaviour: the secret bundle holds ``{"db-password": "super-secret"}``; no alias resolver.
    Not exercised: backend construction.
    Scope: function.
    """
    _set_secret(mock_oci_client, b'{"db-password": "super-secret"}')
    return OciVault(backend=mock_oci_backend)


def test_get_valid_returns_json_field_of_secret_ocid(vault: OciVault) -> None:
    assert compare("eq", vault.get(f"{SECRET_OCID}::db-password"), "super-secret")


def test_get_valid_reads_secret_by_ocid(vault: OciVault, mock_oci_client) -> None:
    vault.get(f"{SECRET_OCID}::db-password")

    mock_oci_client.get_secret_bundle.assert_called_once_with(secret_id=SECRET_OCID)


def test_get_valid_resolves_secret_alias_to_ocid(mocker, mock_oci_backend, mock_oci_client) -> None:
    _set_secret(mock_oci_client, b'{"db-password": "super-secret"}')
    resolve = mocker.create_autospec(lambda ref: None, return_value=SECRET_OCID)

    OciVault(backend=mock_oci_backend, resolve_secret_id=resolve).get("oci_global_secret_store::db-password")

    mock_oci_client.get_secret_bundle.assert_called_once_with(secret_id=SECRET_OCID)


def test_get_valid_alias_is_passed_to_the_resolver(mocker, mock_oci_backend, mock_oci_client) -> None:
    _set_secret(mock_oci_client, b'{"db-password": "super-secret"}')
    resolve = mocker.create_autospec(lambda ref: None, return_value=SECRET_OCID)

    OciVault(backend=mock_oci_backend, resolve_secret_id=resolve).get("oci_global_secret_store::db-password")

    resolve.assert_called_once_with("oci_global_secret_store")


@pytest.mark.parametrize("resolved", [None, "not-an-ocid"])
def test_get_invalid_raises_value_error_when_alias_does_not_resolve(mock_oci_backend, resolved: str | None) -> None:
    vault = OciVault(backend=mock_oci_backend, resolve_secret_id=lambda _ref: resolved)

    with pytest.raises(ValueError, match="neither an OCID"):
        vault.get("oci_global_secret_store::db-password")


def test_get_invalid_raises_value_error_on_alias_without_resolver(vault: OciVault) -> None:
    with pytest.raises(ValueError, match="neither an OCID"):
        vault.get("oci_global_secret_store::db-password")


def test_get_invalid_raises_runtime_error_on_non_json_secret(vault: OciVault, mock_oci_client) -> None:
    _set_secret(mock_oci_client, b"plain-text")

    with pytest.raises(RuntimeError, match="not valid JSON"):
        vault.get(f"{SECRET_OCID}::db-password")


def test_get_invalid_raises_value_error_on_malformed_key(vault: OciVault) -> None:
    with pytest.raises(ValueError, match="Invalid vault key"):
        vault.get("no-separator")


def test_get_invalid_raises_runtime_error_without_client(mock_oci_backend) -> None:
    mock_oci_backend.get_client.return_value = None

    with pytest.raises(RuntimeError, match="OCI Secrets client unavailable"):
        OciVault(backend=mock_oci_backend).get(f"{SECRET_OCID}::db-password")


def test_set_valid_writes_new_version_with_field_replaced(mock_oci_backend, mock_oci_client) -> None:
    _set_secret(mock_oci_client, b'{"db-password": "old", "other": "x"}')
    expected = UpdateSecretDetails(
        secret_content=Base64SecretContentDetails(
            content_type="BASE64",
            content=base64.b64encode(b'{"db-password": "new", "other": "x"}').decode("ascii"),
        ),
    )

    OciVault(backend=mock_oci_backend).set(f"{SECRET_OCID}::db-password", "new")

    mock_oci_backend.get_vaults_client.return_value.update_secret.assert_called_once_with(
        secret_id=SECRET_OCID, update_secret_details=expected
    )


def test_set_invalid_raises_runtime_error_on_non_json_secret(vault: OciVault, mock_oci_client) -> None:
    _set_secret(mock_oci_client, b"plain-text")

    with pytest.raises(RuntimeError, match="not valid JSON"):
        vault.set(f"{SECRET_OCID}::db-password", "new")


def test_set_invalid_non_json_secret_is_not_overwritten(vault: OciVault, mock_oci_client, mock_oci_backend) -> None:
    _set_secret(mock_oci_client, b"plain-text")
    with suppress(RuntimeError):
        vault.set(f"{SECRET_OCID}::db-password", "new")

    mock_oci_backend.get_vaults_client.return_value.update_secret.assert_not_called()


def test_set_invalid_raises_value_error_on_alias_without_resolver(vault: OciVault) -> None:
    with pytest.raises(ValueError, match="neither an OCID"):
        vault.set("oci_global_secret_store::db-password", "new")
