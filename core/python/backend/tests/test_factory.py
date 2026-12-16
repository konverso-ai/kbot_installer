"""Tests for backend factory module."""

import pytest

from backend.factory import (
    add_azure_blob_backend,
    add_backend,
    add_builtin_backend,
    add_oci_storage_backend,
    add_s3_storage_backend,
)
from utils.utils_for_unit_tests import compare

AZURE_URL = "https://account.blob.core.windows.net"


def test_add_backend_valid_delegates_name_and_kwargs_to_factory_method(mock_factory_method) -> None:
    """Test add_backend forwards the name, the backend package and kwargs."""
    add_backend("s3", bucket_name="bucket")

    mock_factory_method.assert_called_once_with("s3", "backend", bucket_name="bucket")


def test_add_backend_valid_returns_factory_result(mock_factory_method, stub_backend) -> None:
    """Test add_backend returns what factory_method built."""
    assert compare("is", add_backend("s3"), stub_backend)


@pytest.mark.parametrize(
    "exception",
    [ImportError, AttributeError, TypeError],
)
def test_add_backend_invalid_propagates_factory_errors(mock_factory_method, exception) -> None:
    """Test add_backend propagates factory errors."""
    mock_factory_method.side_effect = exception("boom")

    with pytest.raises(exception, match="boom"):
        add_backend("unknown")


@pytest.mark.parametrize(
    ("region", "expected_kwargs"),
    [
        pytest.param(None, {}, id="default-region"),
        pytest.param("eu-west-3", {"AWS_DEFAULT_REGION": "eu-west-3"}, id="explicit-region"),
    ],
)
def test_add_s3_storage_backend_valid_builds_credentials_from_region(
    mock_s3_credentials_cls, mock_add_backend, region, expected_kwargs
) -> None:
    """Test the S3 credentials are built with the region only when one is given."""
    add_s3_storage_backend(region_name=region)

    mock_s3_credentials_cls.assert_called_once_with(**expected_kwargs)


def test_add_s3_storage_backend_valid_delegates_to_add_backend(
    mock_s3_credentials_cls, mock_add_backend
) -> None:
    """Test the S3 backend is built by name with the credentials."""
    add_s3_storage_backend()

    mock_add_backend.assert_called_once_with(
        name="s3_storage", credentials=mock_s3_credentials_cls.return_value
    )


def test_add_s3_storage_backend_valid_returns_built_backend(
    mock_s3_credentials_cls, mock_add_backend, stub_backend
) -> None:
    """Test the S3 helper returns the backend built by add_backend."""
    assert compare("is", add_s3_storage_backend(), stub_backend)


def test_add_azure_blob_backend_valid_builds_default_credentials(
    mock_azure_credentials_cls, mock_add_backend
) -> None:
    """Test the Azure credentials are built without arguments."""
    add_azure_blob_backend(account_url=AZURE_URL)

    mock_azure_credentials_cls.assert_called_once_with()


def test_add_azure_blob_backend_valid_delegates_to_add_backend(
    mock_azure_credentials_cls, mock_add_backend
) -> None:
    """Test the Azure backend is built by name with the URL and credentials."""
    add_azure_blob_backend(account_url=AZURE_URL)

    mock_add_backend.assert_called_once_with(
        name="azure_blob",
        account_url=AZURE_URL,
        credentials=mock_azure_credentials_cls.return_value,
    )


def test_add_azure_blob_backend_valid_returns_built_backend(
    mock_azure_credentials_cls, mock_add_backend, stub_backend
) -> None:
    """Test the Azure helper returns the backend built by add_backend."""
    assert compare("is", add_azure_blob_backend(account_url=AZURE_URL), stub_backend)


@pytest.mark.parametrize(
    ("auth_method", "expected_kwargs"),
    [
        pytest.param(None, {}, id="default-auth"),
        pytest.param(
            "resource_principal",
            {"OCI_AUTH_METHOD": "resource_principal"},
            id="explicit-auth",
        ),
    ],
)
def test_add_oci_storage_backend_valid_builds_credentials_from_auth_method(
    mock_oci_credentials_cls, mock_add_backend, auth_method, expected_kwargs
) -> None:
    """Test the OCI credentials are built with the auth method only when one is given."""
    add_oci_storage_backend(auth_method=auth_method)

    mock_oci_credentials_cls.assert_called_once_with(**expected_kwargs)


def test_add_oci_storage_backend_valid_delegates_to_add_backend(
    mock_oci_credentials_cls, mock_add_backend
) -> None:
    """Test the OCI backend is built by name with the credentials."""
    add_oci_storage_backend()

    mock_add_backend.assert_called_once_with(
        name="oci_storage", credentials=mock_oci_credentials_cls.return_value
    )


def test_add_oci_storage_backend_valid_returns_built_backend(
    mock_oci_credentials_cls, mock_add_backend, stub_backend
) -> None:
    """Test the OCI helper returns the backend built by add_backend."""
    assert compare("is", add_oci_storage_backend(), stub_backend)


@pytest.mark.parametrize("name", ["s3_storage", "azure_blob", "oci_storage"])
def test_add_builtin_backend_valid_looks_up_matching_helper(mock_factory_function, name) -> None:
    """Test the helper add_{name}_backend of this module is looked up."""
    add_builtin_backend(name)

    mock_factory_function.assert_called_once_with(
        module_name="backend.factory", attribute_name=f"add_{name}_backend"
    )


def test_add_builtin_backend_valid_forwards_kwargs_to_helper(mock_factory_function) -> None:
    """Test the keyword arguments reach the resolved helper."""
    add_builtin_backend("azure_blob", account_url=AZURE_URL)

    mock_factory_function.builder.assert_called_once_with(account_url=AZURE_URL)


def test_add_builtin_backend_valid_returns_helper_result(
    mock_factory_function, stub_backend
) -> None:
    """Test the backend built by the helper is returned."""
    assert compare("is", add_builtin_backend("s3_storage"), stub_backend)


def test_add_builtin_backend_invalid_propagates_lookup_errors(mock_factory_function) -> None:
    """Test add_builtin_backend propagates errors from factory_function."""
    mock_factory_function.side_effect = AttributeError("Class not found")

    with pytest.raises(AttributeError, match="Class not found"):
        add_builtin_backend("unknown")
