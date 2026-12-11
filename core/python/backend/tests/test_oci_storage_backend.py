"""Tests for oci_storage_backend module."""

from unittest.mock import create_autospec

from oci.signer import AbstractBaseSigner

from backend.oci_storage_backend import OciStorageBackend
from utils.utils_for_unit_tests import compare


def test_ocistoragebackend_valid_builds_client_with_config_when_no_signer(
    mock_object_storage_client, mock_oci_credentials
) -> None:
    """Test the client is built from the config alone when the credentials have no signer."""
    OciStorageBackend(mock_oci_credentials)

    mock_object_storage_client.assert_called_once_with({"region": "eu-frankfurt-1"})


def test_ocistoragebackend_valid_builds_client_with_signer_when_present(
    mock_object_storage_client, mock_oci_credentials
) -> None:
    """Test the client is built with the signer returned by the credentials."""
    signer = create_autospec(AbstractBaseSigner, instance=True)
    mock_oci_credentials.to_signer.return_value = signer

    OciStorageBackend(mock_oci_credentials)

    mock_object_storage_client.assert_called_once_with({"region": "eu-frankfurt-1"}, signer=signer)


def test_get_client_valid_returns_built_client(
    mock_object_storage_client, mock_oci_credentials
) -> None:
    """Test get_client returns the ObjectStorageClient built at construction."""
    backend = OciStorageBackend(mock_oci_credentials)

    assert compare("is", backend.get_client(), mock_object_storage_client.return_value)
