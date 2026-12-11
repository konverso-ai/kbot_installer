"""Tests for tools.oci_bucket_diag module."""

import pytest

from tools.oci_bucket_diag import get_signer, main
from utils.utils_for_unit_tests import compare


def test_getsigner_valid_instance_principal(mock_oci) -> None:
    result = get_signer("instance_principal")
    assert compare(
        "is",
        result,
        mock_oci.auth.signers.InstancePrincipalsSecurityTokenSigner.return_value,
    )


def test_getsigner_valid_resource_principal(mock_oci) -> None:
    result = get_signer("resource_principal")
    assert compare("is", result, mock_oci.auth.signers.get_resource_principals_signer.return_value)


def test_getsigner_invalid_unsupported_method(mock_oci) -> None:
    with pytest.raises(ValueError, match="Unsupported"):
        _ = get_signer("password")


def test_main_valid_returns_zero_when_everything_works(mock_oci, stub_argv) -> None:
    stub_argv("--bucket-name", "b", "--namespace", "ns")
    assert compare("eq", main(), 0)


def test_main_valid_resolves_namespace_when_missing(mock_oci, stub_argv) -> None:
    stub_argv("--bucket-name", "b")
    _ = main()
    mock_oci.object_storage.ObjectStorageClient.return_value.get_namespace.assert_called_once_with()


def test_main_valid_skips_namespace_lookup_when_given(mock_oci, stub_argv) -> None:
    stub_argv("--bucket-name", "b", "--namespace", "ns")
    _ = main()
    mock_oci.object_storage.ObjectStorageClient.return_value.get_namespace.assert_not_called()


def test_main_valid_forces_region(mock_oci, stub_argv) -> None:
    stub_argv("--bucket-name", "b", "--region", "eu-paris-1")
    _ = main()
    mock_oci.object_storage.ObjectStorageClient.assert_called_once_with(
        config={"region": "eu-paris-1"},
        signer=mock_oci.auth.signers.InstancePrincipalsSecurityTokenSigner.return_value,
    )


def test_main_valid_uploads_test_object(mock_oci, stub_argv) -> None:
    stub_argv("--bucket-name", "b", "--namespace", "ns")
    _ = main()
    mock_oci.object_storage.ObjectStorageClient.return_value.put_object.assert_called_once_with(
        "ns", "b", "oci_bucket_diag_test.txt", b"oci_bucket_diag test file\n"
    )


def test_main_valid_uses_resource_principal(mock_oci, stub_argv) -> None:
    stub_argv("--bucket-name", "b", "--auth", "resource_principal")
    _ = main()
    mock_oci.auth.signers.get_resource_principals_signer.assert_called_once_with()


def test_main_invalid_missing_bucket_exits(mock_oci, stub_argv) -> None:
    stub_argv()
    with pytest.raises(SystemExit):
        _ = main()


def test_main_valid_fails_when_bucket_missing_without_compartment(
    mock_oci, stub_argv, make_service_error
) -> None:
    mock_oci.object_storage.ObjectStorageClient.return_value.list_objects.side_effect = (
        make_service_error()
    )
    stub_argv("--bucket-name", "b")
    assert compare("eq", main(), 1)


def test_main_valid_creates_bucket_when_missing_with_compartment(
    mock_oci, stub_argv, make_service_error
) -> None:
    client = mock_oci.object_storage.ObjectStorageClient.return_value
    client.list_objects.side_effect = [make_service_error(), client.list_objects.return_value]
    stub_argv("--bucket-name", "b", "--compartment-id", "ocid1.c")
    assert compare("eq", main(), 0)


def test_main_valid_fails_when_bucket_creation_fails(
    mock_oci, stub_argv, make_service_error
) -> None:
    client = mock_oci.object_storage.ObjectStorageClient.return_value
    client.list_objects.side_effect = make_service_error()
    client.create_bucket.side_effect = make_service_error()
    stub_argv("--bucket-name", "b", "--compartment-id", "ocid1.c")
    assert compare("eq", main(), 1)


def test_main_valid_fails_when_listing_objects_fails(
    mock_oci, stub_argv, make_service_error
) -> None:
    client = mock_oci.object_storage.ObjectStorageClient.return_value
    client.list_objects.side_effect = [client.list_objects.return_value, make_service_error()]
    stub_argv("--bucket-name", "b")
    assert compare("eq", main(), 1)


def test_main_valid_fails_when_upload_fails(mock_oci, stub_argv, make_service_error) -> None:
    mock_oci.object_storage.ObjectStorageClient.return_value.put_object.side_effect = (
        make_service_error()
    )
    stub_argv("--bucket-name", "b")
    assert compare("eq", main(), 1)
