"""Tests for storage.config module."""

import pytest
from pydantic import ValidationError

from storage.config import (
    AzureStorageSettings,
    NexusStorageSettings,
    OciStorageSettings,
    S3StorageSettings,
    StorageSectionConfig,
)
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    ("model", "kwargs", "attribute", "expected"),
    [
        pytest.param(S3StorageSettings, {"bucket_name": "b"}, "cluster_name", "", id="s3-cluster-default"),
        pytest.param(S3StorageSettings, {"bucket_name": "b"}, "region_name", "eu-west-1", id="s3-region-default"),
        pytest.param(
            AzureStorageSettings,
            {"account_url": "u", "container_name": "c"},
            "credential_type",
            "default_azure",
            id="azure-credential-default",
        ),
        pytest.param(
            OciStorageSettings,
            {"bucket_name": "b", "namespace_name": "n"},
            "region",
            "eu-frankfurt-1",
            id="oci-region-default",
        ),
        pytest.param(
            NexusStorageSettings, {"domain": "d", "repository": "r"}, "repository", "r", id="nexus-repository"
        ),
    ],
)
def test_settings_valid_field_values(model: type, kwargs: dict, attribute: str, expected: str) -> None:
    assert compare("eq", getattr(model(**kwargs), attribute), expected)


@pytest.mark.parametrize(
    ("model", "kwargs"),
    [
        pytest.param(NexusStorageSettings, {"domain": "d", "repository": "r", "x": 1}, id="nexus-extra"),
        pytest.param(NexusStorageSettings, {"domain": "d"}, id="nexus-missing"),
        pytest.param(S3StorageSettings, {"bucket_name": "b", "x": 1}, id="s3-extra"),
        pytest.param(S3StorageSettings, {}, id="s3-missing"),
        pytest.param(
            AzureStorageSettings,
            {"account_url": "u", "container_name": "c", "credential_type": "other"},
            id="azure-bad-credential",
        ),
        pytest.param(OciStorageSettings, {"bucket_name": "b"}, id="oci-missing"),
        pytest.param(StorageSectionConfig, {}, id="section-missing"),
    ],
)
def test_settings_invalid_payload_raises(model: type, kwargs: dict) -> None:
    with pytest.raises(ValidationError):
        model(**kwargs)


def test_storagesectionconfig_valid_keeps_each_backend_settings() -> None:
    nexus = NexusStorageSettings(domain="d", repository="r")
    config = StorageSectionConfig(
        nexus=nexus,
        s3=S3StorageSettings(bucket_name="b"),
        azure=AzureStorageSettings(account_url="u", container_name="c"),
        oci=OciStorageSettings(bucket_name="b", namespace_name="n"),
    )
    assert compare("eq", config.nexus, nexus)
