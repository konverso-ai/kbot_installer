"""Tests for storage.base module."""

import pytest

from storage.base import StorageBackendEnum, StorageBase
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        pytest.param("nexus", StorageBackendEnum.NEXUS, id="nexus"),
        pytest.param("s3", StorageBackendEnum.S3, id="s3"),
        pytest.param("azure", StorageBackendEnum.AZURE, id="azure"),
        pytest.param("oci", StorageBackendEnum.OCI, id="oci"),
        pytest.param("azure_blob", StorageBackendEnum.AZURE, id="legacy-azure"),
        pytest.param("amazon_s3", StorageBackendEnum.S3, id="legacy-s3"),
        pytest.param("oci_object_storage", StorageBackendEnum.OCI, id="legacy-oci"),
    ],
)
def test_storagebackendenum_valid_resolves_name_and_legacy_alias(value: str, expected: StorageBackendEnum) -> None:
    assert compare("is", StorageBackendEnum(value), expected)


@pytest.mark.parametrize("value", [pytest.param("unknown", id="unknown-name"), pytest.param(3, id="non-string")])
def test_storagebackendenum_invalid_unknown_value_raises(value: object) -> None:
    with pytest.raises(ValueError, match="is not a valid StorageBackendEnum"):
        StorageBackendEnum(value)


def test_storagebase_invalid_abstract_class_cannot_be_instantiated() -> None:
    with pytest.raises(TypeError, match="abstract"):
        StorageBase()  # type: ignore[abstract]


def test_storagebase_valid_declares_all_storage_operations() -> None:
    assert compare(
        "eq",
        sorted(StorageBase.__abstractmethods__),
        [
            "delete",
            "delete_folder",
            "download",
            "get",
            "get_name",
            "list",
            "list_files_in_folder",
            "list_folders",
            "restore_soft_deleted_blob",
            "set",
        ],
    )
