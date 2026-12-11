"""Shared fixtures for the downloadable unit tests."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from downloadable.bundle_downloadable import BundleDownloadable
from downloadable.product_downloadable import ProductDownloadable
from git.provider.base import ProviderBase
from installer_support.installation_table import InstallationTable
from storage.base import StorageBackendEnum, StorageBase
from utils.product.product import Product

if TYPE_CHECKING:
    from pathlib import Path
    from unittest.mock import NonCallableMagicMock

    from pytest_mock import MockerFixture


# --- factory ---


@pytest.fixture
def mock_add_selector_provider(mocker: MockerFixture) -> NonCallableMagicMock:
    """Provide a strict mock of the selector provider builder used by the factory.

    Replaces: downloadable.factory.add_selector_provider.
    Kind: mock.
    Behaviour: returns a canned MagicMock; calls are recorded.
    Not exercised: real provider selection and storage backend wiring.
    Scope: function (patch undone after each test).
    """
    return mocker.patch("downloadable.factory.add_selector_provider", autospec=True)


@pytest.fixture
def mock_factory_product_downloadable(mocker: MockerFixture) -> NonCallableMagicMock:
    """Provide a strict mock of the ProductDownloadable class used by the factory.

    Replaces: downloadable.factory.ProductDownloadable.
    Kind: mock.
    Behaviour: returns an autospec instance; constructor calls are recorded.
    Not exercised: real product download.
    Scope: function (patch undone after each test).
    """
    return mocker.patch("downloadable.factory.ProductDownloadable", autospec=True)


@pytest.fixture
def mock_factory_installation_table(mocker: MockerFixture) -> NonCallableMagicMock:
    """Provide a strict mock of the InstallationTable class used by the factory.

    Replaces: downloadable.factory.InstallationTable.
    Kind: mock.
    Behaviour: returns an autospec instance; constructor calls are recorded.
    Not exercised: real table rendering.
    Scope: function (patch undone after each test).
    """
    return mocker.patch("downloadable.factory.InstallationTable", autospec=True)


@pytest.fixture
def stub_version_to_branch(mocker: MockerFixture) -> NonCallableMagicMock:
    """Provide a stub of version_to_branch returning a fixed branch.

    Replaces: downloadable.factory.version_to_branch.
    Kind: stub.
    Behaviour: always returns "stub-branch".
    Not exercised: real version to branch conversion.
    Scope: function (patch undone after each test).
    """
    return mocker.patch("downloadable.factory.version_to_branch", autospec=True, return_value="stub-branch")


# --- bundle_downloadable ---


@pytest.fixture
def mock_bundle_storage(mocker: MockerFixture) -> NonCallableMagicMock:
    """Provide a strict mock of the storage scoped to the bundles area.

    Replaces: nothing (instance handed out by mock_build_configured_storage).
    Kind: mock.
    Behaviour: get() returns None and list() returns no key until configured by the test.
    Not exercised: real storage access.
    Scope: function.
    """
    return mocker.create_autospec(StorageBase, instance=True, spec_set=True)


@pytest.fixture
def mock_artifact_storage(mocker: MockerFixture) -> NonCallableMagicMock:
    """Provide a strict mock of the storage scoped to the artifacts area.

    Replaces: nothing (instance handed out by mock_build_configured_storage).
    Kind: mock.
    Behaviour: all methods return autospec defaults.
    Not exercised: real storage access.
    Scope: function.
    """
    return mocker.create_autospec(StorageBase, instance=True, spec_set=True)


@pytest.fixture
def mock_build_configured_storage(
    mocker: MockerFixture,
    mock_bundle_storage: NonCallableMagicMock,
    mock_artifact_storage: NonCallableMagicMock,
) -> NonCallableMagicMock:
    """Provide a strict mock of build_configured_storage handing out one storage per area.

    Replaces: downloadable.bundle_downloadable.build_configured_storage.
    Kind: mock.
    Behaviour: returns mock_bundle_storage for area "bundles", mock_artifact_storage otherwise.
    Not exercised: real storage backend construction.
    Scope: function (patch undone after each test).
    """
    return mocker.patch(
        "downloadable.bundle_downloadable.build_configured_storage",
        autospec=True,
        side_effect=lambda _backend, area=None: mock_bundle_storage if area == "bundles" else mock_artifact_storage,
    )


@pytest.fixture
def mock_add_writer(mocker: MockerFixture) -> NonCallableMagicMock:
    """Provide a strict mock of add_writer used to cache the bundle descriptor.

    Replaces: downloadable.bundle_downloadable.add_writer.
    Kind: mock.
    Behaviour: returns an autospec-less writer mock; write() is recorded.
    Not exercised: real file writing.
    Scope: function (patch undone after each test).
    """
    return mocker.patch("downloadable.bundle_downloadable.add_writer", autospec=True)


@pytest.fixture
def mock_bundle_installation_table_cls(mocker: MockerFixture) -> NonCallableMagicMock:
    """Provide a strict mock of the InstallationTable class used by the bundle downloadable.

    Replaces: downloadable.bundle_downloadable.InstallationTable.
    Kind: mock.
    Behaviour: returns an autospec instance; constructor calls are recorded.
    Not exercised: real table rendering.
    Scope: function (patch undone after each test).
    """
    return mocker.patch("downloadable.bundle_downloadable.InstallationTable", autospec=True)


@pytest.fixture
def mock_storage_provider_cls(mocker: MockerFixture) -> NonCallableMagicMock:
    """Provide a strict mock of the StorageProvider class used by the bundle downloadable.

    Replaces: downloadable.bundle_downloadable.StorageProvider.
    Kind: mock.
    Behaviour: returns an autospec instance; constructor calls are recorded.
    Not exercised: real artifact download.
    Scope: function (patch undone after each test).
    """
    return mocker.patch("downloadable.bundle_downloadable.StorageProvider", autospec=True)


@pytest.fixture
def mock_bundle_product_downloadable_cls(mocker: MockerFixture) -> NonCallableMagicMock:
    """Provide a strict mock of the ProductDownloadable class used by the bundle downloadable.

    Replaces: downloadable.bundle_downloadable.ProductDownloadable.
    Kind: mock.
    Behaviour: returns an autospec instance whose download() is recorded.
    Not exercised: real product download.
    Scope: function (patch undone after each test).
    """
    return mocker.patch("downloadable.bundle_downloadable.ProductDownloadable", autospec=True)


@pytest.fixture
def stub_bundle_json() -> str:
    """Provide the bundle descriptor served by the bundles storage.

    Replaces: nothing.
    Kind: stub.
    Behaviour: JSON descriptor of ``acme-bundle`` 1.0.0 with products ``child`` and ``parent``.
    Not exercised: other descriptor shapes.
    Scope: function.
    """
    return json.dumps(
        {
            "name": "acme-bundle",
            "version": "1.0.0",
            "versions": [
                {"@name": "child", "build": {"branch": "main", "commit": "child-commit"}},
                {"@name": "parent", "build": {"branch": "main", "commit": "parent-commit"}},
            ],
        }
    )


@pytest.fixture
def make_bundle_downloadable(
    tmp_path: Path,
    stub_bundle_json: str,
    mock_bundle_storage,
    mock_build_configured_storage,  # noqa: ARG001
    mock_add_writer,  # noqa: ARG001
    mock_bundle_installation_table_cls,  # noqa: ARG001
    mock_storage_provider_cls,  # noqa: ARG001
):
    """Provide a factory building a BundleDownloadable over a stored descriptor.

    Replaces: nothing (composes the mock_* fixtures it depends on).
    Kind: data.
    Behaviour: the bundles storage returns stub_bundle_json; the factory forwards optional table/verbose.
    Not exercised: real storage, writing and table rendering.
    Scope: function.
    """
    mock_bundle_storage.get.return_value = stub_bundle_json

    def _make(**kwargs: object) -> BundleDownloadable:
        return BundleDownloadable(
            storage_name=StorageBackendEnum.S3, name="acme-bundle", installer_dir=tmp_path, **kwargs
        )

    return _make


# --- product_downloadable ---


@pytest.fixture
def mock_provider(mocker: MockerFixture) -> NonCallableMagicMock:
    """Provide a strict mock of the provider used to clone products.

    Replaces: nothing (injected through the constructor).
    Kind: mock.
    Behaviour: get_name() returns "github"; clone_and_checkout() does nothing.
    Not exercised: real cloning.
    Scope: function.
    """
    provider = mocker.create_autospec(ProviderBase, instance=True, spec_set=True)
    provider.get_name.return_value = "github"
    return provider


@pytest.fixture
def mock_table(mocker: MockerFixture) -> NonCallableMagicMock:
    """Provide a strict mock of the installation table.

    Replaces: nothing (injected through the constructor).
    Kind: mock.
    Behaviour: all methods record calls and return autospec defaults.
    Not exercised: real table rendering.
    Scope: function.
    """
    return mocker.create_autospec(InstallationTable, instance=True, spec_set=True)


@pytest.fixture
def mock_ensure_directory(mocker: MockerFixture) -> NonCallableMagicMock:
    """Provide a strict mock of ensure_directory that returns the path unchanged.

    Replaces: downloadable.product_downloadable.ensure_directory.
    Kind: stub.
    Behaviour: returns its path argument without creating anything.
    Not exercised: real directory creation (tests use an existing tmp_path).
    Scope: function (patch undone after each test).
    """
    return mocker.patch(
        "downloadable.product_downloadable.ensure_directory",
        autospec=True,
        side_effect=lambda path: path,
    )


@pytest.fixture
def mock_from_xml_file(mocker: MockerFixture) -> NonCallableMagicMock:
    """Provide a strict mock of Product.from_xml_file.

    Replaces: utils.product.product.Product.from_xml_file.
    Kind: mock.
    Behaviour: returns an autospec default until configured by the test.
    Not exercised: real XML parsing.
    Scope: function (patch undone after each test).
    """
    return mocker.patch.object(Product, "from_xml_file", autospec=True)


@pytest.fixture
def mock_from_json_file(mocker: MockerFixture) -> NonCallableMagicMock:
    """Provide a strict mock of Product.from_json_file.

    Replaces: utils.product.product.Product.from_json_file.
    Kind: mock.
    Behaviour: returns an autospec default until configured by the test.
    Not exercised: real JSON parsing.
    Scope: function (patch undone after each test).
    """
    return mocker.patch.object(Product, "from_json_file", autospec=True)


@pytest.fixture
def mock_merge(mocker: MockerFixture) -> NonCallableMagicMock:
    """Provide a strict mock of Product.merge.

    Replaces: utils.product.product.Product.merge.
    Kind: mock.
    Behaviour: returns an autospec default until configured by the test.
    Not exercised: real product merging.
    Scope: function (patch undone after each test).
    """
    return mocker.patch.object(Product, "merge", autospec=True)


@pytest.fixture
def make_downloadable(mock_provider, mock_table, mock_ensure_directory):  # noqa: ARG001
    """Provide a factory building a ProductDownloadable over the mocked provider and table.

    Replaces: nothing (composes mock_provider, mock_table and mock_ensure_directory).
    Kind: data.
    Behaviour: dependencies are included only when asked for.
    Not exercised: real provider, table and directory creation.
    Scope: function.
    """

    def _make(product: Product, *, include_dependencies: bool = False) -> ProductDownloadable:
        return ProductDownloadable(
            product=product, provider=mock_provider, table=mock_table, include_dependencies=include_dependencies
        )

    return _make
