"""Tests for the downloadable factory module."""

from __future__ import annotations

from pathlib import Path

import pytest

from downloadable.factory import add_downloadable, build_downloadable
from storage.base import StorageBackendEnum
from utils.product.build import Build
from utils.product.product import Product
from utils.utils_for_unit_tests import compare


def _call_build(tmp_path: Path, **overrides: object) -> object:
    arguments = {
        "product": "jira",
        "version": "2025.03-dev",
        "bundle": None,
        "installer_path": tmp_path,
        "storage_backend": StorageBackendEnum.NEXUS,
        "include_dependencies": False,
    }
    return build_downloadable(**{**arguments, **overrides})


def test_adddownloadable_valid_delegates_to_factory_method(mocker) -> None:
    """add_downloadable forwards name, package and kwargs to factory_method."""
    mock_factory_method = mocker.patch("downloadable.factory.factory_method", autospec=True)

    add_downloadable("product", foo="bar")

    mock_factory_method.assert_called_once_with(name="product", package="downloadable", foo="bar")


def test_adddownloadable_valid_returns_factory_result(mocker) -> None:
    """add_downloadable returns what factory_method built."""
    mock_factory_method = mocker.patch("downloadable.factory.factory_method", autospec=True)

    assert compare("is", add_downloadable("product"), mock_factory_method.return_value)


def test_builddownloadable_valid_bundle_mode_wires_bundle_downloadable(mocker, tmp_path: Path) -> None:
    """With a bundle, BundleDownloadable receives storage, name, directory and verbosity."""
    mock_bundle_cls = mocker.patch("downloadable.factory.BundleDownloadable", autospec=True)

    _call_build(
        tmp_path,
        product="kbot",
        version=None,
        bundle="ev-basic-2025.03.0016",
        storage_backend=StorageBackendEnum.NEXUS,
        verbose=True,
    )

    mock_bundle_cls.assert_called_once_with(
        storage_name=StorageBackendEnum.NEXUS,
        name="ev-basic-2025.03.0016",
        installer_dir=tmp_path,
        verbose=True,
    )


def test_builddownloadable_valid_bundle_mode_returns_bundle_downloadable(mocker, tmp_path: Path) -> None:
    """With a bundle, the BundleDownloadable instance is returned."""
    mock_bundle_cls = mocker.patch("downloadable.factory.BundleDownloadable", autospec=True)

    assert compare("is", _call_build(tmp_path, bundle="ev-basic"), mock_bundle_cls.return_value)


def test_builddownloadable_invalid_product_mode_requires_version(tmp_path: Path) -> None:
    """Without a bundle, a missing version raises ValueError."""
    with pytest.raises(ValueError, match="version"):
        _call_build(tmp_path, version=None)


@pytest.mark.parametrize(
    ("provider", "expected"),
    [
        pytest.param((), ["storage", "github", "bitbucket"], id="default-order"),
        pytest.param(("github", "bitbucket"), ["github", "bitbucket"], id="explicit-order"),
    ],
)
def test_builddownloadable_valid_product_mode_selects_providers(
    tmp_path: Path,
    mock_add_selector_provider,
    mock_factory_product_downloadable,  # noqa: ARG001
    mock_factory_installation_table,  # noqa: ARG001
    stub_version_to_branch,  # noqa: ARG001
    provider: tuple[str, ...],
    expected: list[str],
) -> None:
    """The requested providers, or the default order, are handed to the selector."""
    _call_build(tmp_path, provider=provider)

    mock_add_selector_provider.assert_called_once_with(
        provider_names=expected, storage_backend=StorageBackendEnum.NEXUS
    )


@pytest.mark.parametrize("include_dependencies", [True, False])
def test_builddownloadable_valid_product_mode_wires_product_downloadable(
    tmp_path: Path,
    mock_add_selector_provider,
    mock_factory_product_downloadable,
    mock_factory_installation_table,
    stub_version_to_branch,  # noqa: ARG001
    include_dependencies: bool,
) -> None:
    """The product, selector provider, table and dependency flag reach ProductDownloadable."""
    _call_build(tmp_path, include_dependencies=include_dependencies, verbose=True)

    mock_factory_product_downloadable.assert_called_once_with(
        product=Product(name="jira", build=Build(branch="stub-branch")),
        provider=mock_add_selector_provider.return_value,
        table=mock_factory_installation_table.return_value,
        include_dependencies=include_dependencies,
    )


def test_builddownloadable_valid_product_mode_forwards_verbose_to_table(
    tmp_path: Path,
    mock_add_selector_provider,  # noqa: ARG001
    mock_factory_product_downloadable,  # noqa: ARG001
    mock_factory_installation_table,
    stub_version_to_branch,  # noqa: ARG001
) -> None:
    """The verbose flag configures the installation table."""
    _call_build(tmp_path, verbose=True)

    mock_factory_installation_table.assert_called_once_with(verbose=True)


def test_builddownloadable_valid_product_mode_returns_product_downloadable(
    tmp_path: Path,
    mock_add_selector_provider,  # noqa: ARG001
    mock_factory_product_downloadable,
    mock_factory_installation_table,  # noqa: ARG001
    stub_version_to_branch,  # noqa: ARG001
) -> None:
    """Without a bundle, the ProductDownloadable instance is returned."""
    assert compare("is", _call_build(tmp_path), mock_factory_product_downloadable.return_value)
