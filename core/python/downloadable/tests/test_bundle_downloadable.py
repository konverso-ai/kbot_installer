"""Tests for BundleDownloadable."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import call

import pytest

from downloadable.bundle_downloadable import (
    LOCAL_BUNDLE_FILE_NAME,
    BundleDownloadable,
    find_latest_bundle_name,
)
from storage.base import StorageBackendEnum
from utils.bundle import Bundle
from utils.utils_for_unit_tests import compare

BUNDLE_JSON = json.dumps(
    {
        "name": "acme-bundle",
        "version": "1.0.0",
        "versions": [
            {"@name": "child", "build": {"branch": "main", "commit": "child-commit"}},
            {"@name": "parent", "build": {"branch": "main", "commit": "parent-commit"}},
        ],
    }
)

KEYS = (
    "ev-basic-2025.03.0016.json",
    "ev-basic-2025.3.0018.json",
    "ev-basic-2026.01.0001.json",
    "ev-basic-plus-2025.03.0099.json",
    "other/ev-basic-2025.03.0050.json",
    "ev-basic-2025.03.0017.txt",
    "ev-basic-.json",
    "ev-basic-garbage.json",
    "unrelated-2025.03.0099.json",
)


@pytest.fixture
def make_bundle_downloadable(
    tmp_path: Path,
    mock_bundle_storage,
    mock_build_configured_storage,  # noqa: ARG001
    mock_add_writer,  # noqa: ARG001
    mock_bundle_installation_table_cls,  # noqa: ARG001
    mock_storage_provider_cls,  # noqa: ARG001
):
    """Provide a factory building a BundleDownloadable over a stored descriptor.

    Replaces: nothing (composes the mock_* fixtures it depends on).
    Kind: data.
    Behaviour: the bundles storage returns BUNDLE_JSON; the factory forwards optional table/verbose.
    Not exercised: real storage, writing and table rendering.
    Scope: function.
    """
    mock_bundle_storage.get.return_value = BUNDLE_JSON

    def _make(**kwargs: object) -> BundleDownloadable:
        return BundleDownloadable(
            storage_name=StorageBackendEnum.S3, name="acme-bundle", installer_dir=tmp_path, **kwargs
        )

    return _make


def test_bundledownloadable_valid_fetches_descriptor_from_bundles_storage(
    make_bundle_downloadable, mock_bundle_storage
) -> None:
    """The descriptor is read from the bundles storage under its file name."""
    make_bundle_downloadable()

    mock_bundle_storage.get.assert_called_once_with(str(Bundle.file_name("acme-bundle")))


def test_bundledownloadable_valid_caches_descriptor_locally(
    make_bundle_downloadable, mock_add_writer, tmp_path: Path
) -> None:
    """The raw descriptor is cached under the fixed local file name."""
    make_bundle_downloadable()

    mock_add_writer.return_value.write.assert_called_once_with(BUNDLE_JSON, tmp_path / LOCAL_BUNDLE_FILE_NAME)


def test_bundledownloadable_valid_uses_text_writer(make_bundle_downloadable, mock_add_writer) -> None:
    """The descriptor is written with the text writer."""
    make_bundle_downloadable()

    mock_add_writer.assert_called_once_with("text")


def test_bundledownloadable_valid_builds_one_storage_per_area(
    make_bundle_downloadable, mock_build_configured_storage
) -> None:
    """Bundles and artifacts storages are built for the configured backend."""
    make_bundle_downloadable()

    mock_build_configured_storage.assert_has_calls([call("s3", area="bundles"), call("s3", area="artifacts")])


def test_bundledownloadable_valid_provider_reads_artifacts_storage(
    make_bundle_downloadable, mock_storage_provider_cls, mock_artifact_storage
) -> None:
    """Products are downloaded through a StorageProvider on the artifacts storage."""
    make_bundle_downloadable()

    mock_storage_provider_cls.assert_called_once_with(storage=mock_artifact_storage)


def test_bundledownloadable_valid_creates_table_with_verbose(
    make_bundle_downloadable, mock_bundle_installation_table_cls
) -> None:
    """Without a table, a new one is created with the verbose flag."""
    make_bundle_downloadable(verbose=True)

    mock_bundle_installation_table_cls.assert_called_once_with(verbose=True)


def test_bundledownloadable_valid_keeps_given_table(
    make_bundle_downloadable, mock_bundle_installation_table_cls, mocker
) -> None:
    """A given table is used as is, no other table is created."""
    make_bundle_downloadable(table=mocker.sentinel.table)

    mock_bundle_installation_table_cls.assert_not_called()


def test_bundledownloadable_invalid_missing_descriptor_raises(make_bundle_downloadable, mock_bundle_storage) -> None:
    """A missing bundle descriptor raises ValueError."""
    mock_bundle_storage.get.return_value = None

    with pytest.raises(ValueError, match="was not found"):
        make_bundle_downloadable()


def test_download_valid_fits_table_to_product_names(
    make_bundle_downloadable, mock_bundle_installation_table_cls, tmp_path: Path
) -> None:
    """The table is sized for every product name of the bundle."""
    seen: list[str] = []
    mock_bundle_installation_table_cls.return_value.fit_product_names.side_effect = seen.extend
    downloadable = make_bundle_downloadable()

    downloadable.download(tmp_path)

    assert compare("eq", seen, ["child", "parent"])


def test_download_valid_downloads_each_product(
    make_bundle_downloadable, mock_bundle_product_downloadable_cls, tmp_path: Path
) -> None:
    """Each product of the bundle gets its own ProductDownloadable."""
    downloadable = make_bundle_downloadable()

    downloadable.download(tmp_path)

    assert compare(
        "eq",
        [c.kwargs["product"].name for c in mock_bundle_product_downloadable_cls.call_args_list],
        ["child", "parent"],
    )


def test_download_valid_never_includes_dependencies(
    make_bundle_downloadable, mock_bundle_product_downloadable_cls, tmp_path: Path
) -> None:
    """Bundle products follow the descriptor, never their own dependencies."""
    downloadable = make_bundle_downloadable()

    downloadable.download(tmp_path)

    assert compare(
        "eq",
        [c.kwargs["include_dependencies"] for c in mock_bundle_product_downloadable_cls.call_args_list],
        [False, False],
    )


def test_download_valid_shares_storage_provider(
    make_bundle_downloadable, mock_bundle_product_downloadable_cls, mock_storage_provider_cls, tmp_path: Path
) -> None:
    """Every product is downloaded through the bundle's storage provider."""
    downloadable = make_bundle_downloadable()

    downloadable.download(tmp_path)

    assert compare(
        "eq",
        [c.kwargs["provider"] for c in mock_bundle_product_downloadable_cls.call_args_list],
        [mock_storage_provider_cls.return_value] * 2,
    )


def test_download_valid_downloads_into_path(
    make_bundle_downloadable, mock_bundle_product_downloadable_cls, tmp_path: Path
) -> None:
    """Each product is downloaded into the given path."""
    downloadable = make_bundle_downloadable()

    downloadable.download(tmp_path)

    mock_bundle_product_downloadable_cls.return_value.download.assert_has_calls([call(tmp_path)] * 2)


@pytest.mark.parametrize(
    ("name", "version", "expected"),
    [
        pytest.param("ev-basic", "2025.03.0016", "ev-basic-2025.3.0018", id="highest-parsed-version"),
        pytest.param("ev-basic", "2026.01.0000", "ev-basic-2026.01.0001", id="other-major-minor"),
    ],
)
def test_findlatestbundlename_valid_picks_highest_version(
    mock_bundle_storage, name: str, version: str, expected: str
) -> None:
    """Versions are compared once parsed; other names, folders and extensions are ignored."""
    mock_bundle_storage.list.return_value = iter(KEYS)
    parsed = Bundle(name=name, version=version, versions=[]).version

    assert compare("eq", find_latest_bundle_name(mock_bundle_storage, name, parsed), expected)


def test_findlatestbundlename_invalid_no_matching_bundle_raises(mock_bundle_storage) -> None:
    """No bundle with the same major.minor raises a ValueError."""
    mock_bundle_storage.list.return_value = iter(KEYS)
    parsed = Bundle(name="ev-basic", version="2024.01.0001", versions=[]).version

    with pytest.raises(ValueError, match=r"No bundle 'ev-basic' 2024\.01\.\* found in storage"):
        find_latest_bundle_name(mock_bundle_storage, "ev-basic", parsed)
