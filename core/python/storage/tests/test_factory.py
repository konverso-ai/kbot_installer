"""Tests for storage factory module."""

import pytest

from storage.factory import (
    add_azure_storage,
    add_builtin_storage,
    add_oci_storage,
    add_s3_storage,
    add_storage,
    add_storage_from_config,
    add_storage_from_settings,
)
from utils.utils_for_unit_tests import compare

# --- factory ---


# --- add_storage ---


@pytest.mark.parametrize(
    ("name", "kwargs"),
    [
        pytest.param("nexus", {"domain": "example.com", "repository": "raw"}, id="nexus"),
        pytest.param("s3", {"bucket_name": "bucket"}, id="s3"),
    ],
)
def test_addstorage_valid_delegates_to_factory(mock_factory_method, name: str, kwargs: dict) -> None:
    add_storage(name, **kwargs)
    mock_factory_method.assert_called_once_with(name, "storage", **kwargs)


def test_addstorage_valid_returns_factory_result(mock_factory_method) -> None:
    assert compare("is", add_storage("s3"), mock_factory_method.return_value)


@pytest.mark.parametrize("expected", [ImportError, AttributeError, TypeError])
def test_addstorage_invalid_propagates_factory_errors(mock_factory_method, expected: type[Exception]) -> None:
    mock_factory_method.side_effect = expected("boom")
    with pytest.raises(expected, match="boom"):
        add_storage("unknown")


# --- add_s3_storage ---


def test_adds3storage_valid_builds_backend(mock_add_builtin_backend, mock_add_storage) -> None:
    add_s3_storage(bucket_name="bucket", cluster_name="cluster")
    mock_add_builtin_backend.assert_called_once_with(name="s3_storage", region_name=None)


def test_adds3storage_valid_builds_storage(mock_add_builtin_backend, mock_add_storage) -> None:
    add_s3_storage(bucket_name="bucket", cluster_name="cluster")
    mock_add_storage.assert_called_once_with(
        name="s3", backend=mock_add_builtin_backend.return_value, bucket_name="bucket", cluster_name="cluster"
    )


def test_adds3storage_valid_returns_storage(mock_add_builtin_backend, mock_add_storage) -> None:
    assert compare("is", add_s3_storage(bucket_name="bucket"), mock_add_storage.return_value)


# --- add_azure_storage ---


def test_addazurestorage_valid_builds_backend(mock_add_builtin_backend, mock_add_storage) -> None:
    add_azure_storage(account_url="https://account.blob.core.windows.net", container_name="container")
    mock_add_builtin_backend.assert_called_once_with(
        name="azure_blob", account_url="https://account.blob.core.windows.net"
    )


def test_addazurestorage_valid_builds_storage(mock_add_builtin_backend, mock_add_storage) -> None:
    add_azure_storage(account_url="https://account.blob.core.windows.net", container_name="container")
    mock_add_storage.assert_called_once_with(
        name="azure", backend=mock_add_builtin_backend.return_value, container_name="container"
    )


def test_addazurestorage_valid_returns_storage(mock_add_builtin_backend, mock_add_storage) -> None:
    assert compare("is", add_azure_storage("https://a", "c"), mock_add_storage.return_value)


# --- add_oci_storage ---


def test_addocistorage_valid_builds_backend(mock_add_builtin_backend, mock_add_storage) -> None:
    add_oci_storage(bucket_name="bucket", namespace_name="namespace")
    mock_add_builtin_backend.assert_called_once_with(name="oci_storage", auth_method=None)


def test_addocistorage_valid_builds_storage(mock_add_builtin_backend, mock_add_storage) -> None:
    add_oci_storage(bucket_name="bucket", namespace_name="namespace")
    mock_add_storage.assert_called_once_with(
        name="oci", backend=mock_add_builtin_backend.return_value, bucket_name="bucket", namespace_name="namespace"
    )


def test_addocistorage_valid_returns_storage(mock_add_builtin_backend, mock_add_storage) -> None:
    assert compare("is", add_oci_storage("bucket", "ns"), mock_add_storage.return_value)


# --- add_storage_from_config ---


@pytest.mark.parametrize(
    ("area", "repository"),
    [pytest.param("bundles", "bundles", id="area"), pytest.param(None, "raw", id="configured")],
)
def test_addstoragefromconfig_valid_nexus_repository(
    make_storage_config, mock_add_storage, area: str | None, repository: str
) -> None:
    add_storage_from_config(make_storage_config(), "nexus", area, "auth")
    mock_add_storage.assert_called_once_with("nexus", domain="nexus.example.com", repository=repository, auth="auth")


@pytest.mark.parametrize(
    ("cluster_name", "area", "expected"),
    [
        pytest.param("prefix", "bundles", "prefix/bundles", id="cluster-and-area"),
        pytest.param("", "bundles", "bundles", id="area-only"),
        pytest.param("", None, None, id="neither"),
        pytest.param("prefix", None, "prefix", id="cluster-only"),
    ],
)
def test_addstoragefromconfig_valid_s3_prefix(
    make_storage_config, mock_add_builtin_storage, cluster_name: str, area: str | None, expected: str | None
) -> None:
    add_storage_from_config(make_storage_config(cluster_name), "s3", area)
    mock_add_builtin_storage.assert_called_once_with("s3", bucket_name="configured", cluster_name=expected)


@pytest.mark.parametrize(
    ("backend", "area", "container"),
    [
        pytest.param("azure", "artifacts", "artifacts", id="area"),
        pytest.param("azure", None, "configured", id="configured"),
        pytest.param("azure_blob", "doc", "doc", id="legacy-name"),
    ],
)
def test_addstoragefromconfig_valid_azure_container(
    make_storage_config, mock_add_builtin_storage, backend: str, area: str | None, container: str
) -> None:
    add_storage_from_config(make_storage_config(), backend, area)
    mock_add_builtin_storage.assert_called_once_with(
        "azure", account_url="https://acct.blob.core.windows.net", container_name=container
    )


@pytest.mark.parametrize(
    ("area", "bucket"),
    [pytest.param("bundles", "bundles", id="area"), pytest.param(None, "configured", id="configured")],
)
def test_addstoragefromconfig_valid_oci_bucket(
    make_storage_config, mock_add_builtin_storage, area: str | None, bucket: str
) -> None:
    add_storage_from_config(make_storage_config(), "oci", area)
    mock_add_builtin_storage.assert_called_once_with("oci", bucket_name=bucket, namespace_name="ns")


def test_addstoragefromconfig_valid_returns_builtin_storage(make_storage_config, mock_add_builtin_storage) -> None:
    assert compare("is", add_storage_from_config(make_storage_config(), "oci"), mock_add_builtin_storage.return_value)


def test_addstoragefromconfig_invalid_unknown_backend_raises(make_storage_config) -> None:
    with pytest.raises(ValueError, match="Unknown storage backend"):
        add_storage_from_config(make_storage_config(), "unknown")


# --- add_storage_from_settings ---


def test_addstoragefromsettings_valid_provider_setting_selects_azure(mock_add_azure_storage) -> None:
    settings = {
        "storage_bucket_provider": "azure_blob",
        **{"kbot_storage_account": "https://acct", "storage_account_container_name": "container"},
    }
    add_storage_from_settings(settings.get)
    mock_add_azure_storage.assert_called_once_with(account_url="https://acct", container_name="container")


def test_addstoragefromsettings_valid_returns_built_storage(mock_add_azure_storage) -> None:
    result = add_storage_from_settings(
        {"kbot_storage_account": "https://acct", "storage_account_container_name": "container"}.get, "azure"
    )
    assert compare("is", result, mock_add_azure_storage.return_value)


def test_addstoragefromsettings_valid_s3_settings(mock_add_s3_storage) -> None:
    settings = {"aws_s3_bucket_name": "bucket", "cluster_name": "cluster", "aws_s3_region": "eu-west-3"}
    add_storage_from_settings(settings.get, "amazon_s3")
    mock_add_s3_storage.assert_called_once_with(bucket_name="bucket", cluster_name="cluster", region_name="eu-west-3")


@pytest.mark.parametrize(
    ("auth", "expected"),
    [pytest.param(None, "instance_principal", id="default"), pytest.param("config_file", "config_file", id="given")],
)
def test_addstoragefromsettings_valid_oci_settings(mock_add_oci_storage, auth: str | None, expected: str) -> None:
    settings = {
        "oci_object_storage_bucket_name": "oci-bucket",
        "oci_object_storage_namespace": "ns",
        "oci_object_storage_auth": auth,
    }
    add_storage_from_settings(settings.get, "oci")
    mock_add_oci_storage.assert_called_once_with(bucket_name="oci-bucket", namespace_name="ns", auth_method=expected)


@pytest.mark.parametrize(
    ("settings", "provider", "match"),
    [
        pytest.param({}, None, "storage_bucket_provider", id="no-provider"),
        pytest.param({}, "azure_blob", "kbot_storage_account", id="missing-setting"),
        pytest.param({"kbot_storage_account": ""}, "azure", "kbot_storage_account", id="empty-setting"),
        pytest.param({}, "nexus", "cannot be built from settings", id="nexus"),
        pytest.param({}, "unknown", "Unknown storage backend", id="unknown"),
    ],
)
def test_addstoragefromsettings_invalid_settings_raise(settings: dict, provider: str | None, match: str) -> None:
    with pytest.raises(ValueError, match=match):
        add_storage_from_settings(settings.get, provider)


# --- add_builtin_storage ---


@pytest.mark.parametrize("name", ["s3", "azure", "oci"])
def test_addbuiltinstorage_valid_looks_up_matching_helper(mock_factory_function, name: str) -> None:
    add_builtin_storage(name)
    mock_factory_function.assert_called_once_with(module_name="storage.factory", attribute_name=f"add_{name}_storage")


def test_addbuiltinstorage_valid_calls_helper_with_kwargs(mock_factory_function) -> None:
    add_builtin_storage("s3", bucket_name="bucket")
    mock_factory_function.return_value.assert_called_once_with(bucket_name="bucket")


def test_addbuiltinstorage_valid_returns_helper_result(mock_factory_function) -> None:
    assert compare("is", add_builtin_storage("s3"), mock_factory_function.return_value.return_value)


def test_addbuiltinstorage_invalid_lookup_error_propagates(mock_factory_function) -> None:
    mock_factory_function.side_effect = AttributeError("Class not found")
    with pytest.raises(AttributeError, match="Class not found"):
        add_builtin_storage("unknown")
