"""Shared fixtures for the upgradable unit tests."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import NonCallableMagicMock, create_autospec

import pytest
from pytest_mock import MockerFixture

from git.versioner.base import VersionerBase
from storage.base import StorageBackendEnum, StorageBase
from upgradable.installer_upgradable import InstallerUpgradable
from utils.version import Version

_MODULE = "upgradable.installer_upgradable"


# --- installer_upgradable ---
@pytest.fixture
def make_upgradable(tmp_path: Path) -> Callable[..., InstallerUpgradable]:
    """Return a factory of ``InstallerUpgradable`` rooted at the test's tmp_path.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``make_upgradable(**kwargs)`` builds the upgrade for ``tmp_path`` on the NEXUS backend; kwargs
        (product, version, bundle, branch, force, ...) are forwarded.
    Not exercised: nothing.
    Scope: function.
    """

    def _make(**kwargs: Any) -> InstallerUpgradable:
        return InstallerUpgradable(tmp_path, StorageBackendEnum.NEXUS, **kwargs)

    return _make


@pytest.fixture
def mock_installer_service(mocker: MockerFixture) -> Any:
    """Provide a mock of ``InstallerService`` as used by ``upgradable.installer_upgradable``.

    Replaces: upgradable.installer_upgradable.InstallerService.
    Kind: mock.
    Behaviour: ``load_product_dirs()`` returns an empty list unless the test overrides it.
    Not exercised: reading products from disk.
    Scope: function.
    """
    service_cls = mocker.patch(f"{_MODULE}.InstallerService", autospec=True)
    service_cls.return_value.load_product_dirs.return_value = []
    return service_cls


@pytest.fixture
def make_installed(tmp_path: Path, mock_installer_service: Any) -> Callable[..., list[tuple[Path, Any]]]:
    """Return a factory declaring installed products.

    Replaces: nothing (feeds ``InstallerService.load_product_dirs``).
    Kind: stub.
    Behaviour: ``make_installed(("demo", "2025.03"), ("other", None), ...)`` creates the folders under tmp_path,
        makes ``load_product_dirs`` return the ``(folder, product)`` pairs (products expose ``name`` and a
        ``version``) and returns them.
    Not exercised: real description files.
    Scope: function.
    """

    def _make(*products: tuple[str, str | None]) -> list[tuple[Path, Any]]:
        entries = []
        for name, version in products:
            (tmp_path / name).mkdir(exist_ok=True)
            product = NonCallableMagicMock(spec_set=["name", "version"])
            product.name = name
            product.version = Version(version) if version else None
            entries.append((tmp_path / name, product))
        mock_installer_service.return_value.load_product_dirs.return_value = entries
        return entries

    return _make


@pytest.fixture
def mock_local_copy_kind(mocker: MockerFixture) -> Any:
    """Provide a mock of ``ProductDownloadable`` whose ``local_copy_kind`` is driven by a name table.

    Replaces: upgradable.installer_upgradable.ProductDownloadable.
    Kind: stub.
    Behaviour: ``local_copy_kind(path)`` returns ``mock.kinds.get(path.name)`` (``None`` = storage download);
        ``mock.kinds`` is an empty dict the test fills.
    Not exercised: detection of symlinks, builds and git working copies on disk.
    Scope: function.
    """
    product_downloadable = mocker.patch(f"{_MODULE}.ProductDownloadable", autospec=True)
    product_downloadable.kinds = {}
    product_downloadable.local_copy_kind.side_effect = lambda path: product_downloadable.kinds.get(path.name)
    return product_downloadable


@pytest.fixture
def mock_versioner(mocker: MockerFixture) -> Any:
    """Provide a mock git versioner returned by ``add_versioner_for_repository_remote``.

    Replaces: upgradable.installer_upgradable.add_versioner_for_repository_remote.
    Kind: mock.
    Behaviour: a clean working copy (no change) with no local or remote branch, no default branch, on
        ``current`` branch; ``mock_versioner.factory`` is the patched factory.
    Not exercised: git itself.
    Scope: function.
    """
    versioner = create_autospec(VersionerBase, instance=True)
    versioner.status.return_value.changed = []
    versioner.list_remote_tracking_branches.return_value = []
    versioner.list_local_branches.return_value = []
    versioner.default_remote_branch.return_value = None
    versioner.current_branch.return_value = "current"
    versioner.factory = mocker.patch(f"{_MODULE}.add_versioner_for_repository_remote", autospec=True)
    versioner.factory.return_value = versioner
    return versioner


@pytest.fixture
def stub_version_to_branch(mocker: MockerFixture) -> Any:
    """Provide a stub of ``version_to_branch``.

    Replaces: upgradable.installer_upgradable.version_to_branch.
    Kind: stub.
    Behaviour: maps ``"2026.01"`` to ``"release-2026.01-dev"``.
    Not exercised: the real branch naming rules.
    Scope: function.
    """
    return mocker.patch(f"{_MODULE}.version_to_branch", autospec=True, side_effect=lambda v: f"release-{v}-dev")


@pytest.fixture
def mock_storage(mocker: MockerFixture) -> Any:
    """Provide a mock bundle storage returned by ``build_configured_storage``.

    Replaces: upgradable.installer_upgradable.build_configured_storage.
    Kind: mock.
    Behaviour: ``storage.get`` returns ``None`` (bundle not found) unless the test sets a return value;
        ``storage.factory`` is the patched factory.
    Not exercised: the real storage backends.
    Scope: function.
    """
    storage = create_autospec(StorageBase, instance=True)
    storage.get.return_value = None
    storage.factory = mocker.patch(f"{_MODULE}.build_configured_storage", autospec=True, return_value=storage)
    return storage


@pytest.fixture
def mock_find_latest_bundle_name(mocker: MockerFixture) -> Any:
    """Provide a mock of ``find_latest_bundle_name``.

    Replaces: upgradable.installer_upgradable.find_latest_bundle_name.
    Kind: mock.
    Behaviour: returns ``"ev-2026.01.0003"``.
    Not exercised: the search of the latest bundle in storage.
    Scope: function.
    """
    return mocker.patch(f"{_MODULE}.find_latest_bundle_name", autospec=True, return_value="ev-2026.01.0003")


@pytest.fixture
def mock_build_downloadable(mocker: MockerFixture) -> Any:
    """Provide a mock of ``build_downloadable``.

    Replaces: upgradable.installer_upgradable.build_downloadable.
    Kind: mock.
    Behaviour: returns an autospecced downloadable whose ``download`` does nothing.
    Not exercised: the product downloads.
    Scope: function.
    """
    return mocker.patch(f"{_MODULE}.build_downloadable", autospec=True)


@pytest.fixture
def mock_bundle_downloadable(mocker: MockerFixture) -> Any:
    """Provide a mock of ``BundleDownloadable``.

    Replaces: upgradable.installer_upgradable.BundleDownloadable.
    Kind: mock.
    Behaviour: instances' ``download`` does nothing.
    Not exercised: the bundle downloads.
    Scope: function.
    """
    return mocker.patch(f"{_MODULE}.BundleDownloadable", autospec=True)


@pytest.fixture
def mock_shutil(mocker: MockerFixture) -> Any:
    """Provide a mock of ``shutil`` as used by ``upgradable.installer_upgradable``.

    Replaces: upgradable.installer_upgradable.shutil.
    Kind: mock.
    Behaviour: ``rmtree`` does nothing (folders stay on disk).
    Not exercised: the real deletion of folders.
    Scope: function.
    """
    return mocker.patch(f"{_MODULE}.shutil", autospec=True)


@pytest.fixture
def mock_datetime(mocker: MockerFixture) -> Any:
    """Provide a frozen ``datetime`` as used by ``upgradable.installer_upgradable``.

    Replaces: upgradable.installer_upgradable.datetime.
    Kind: stub.
    Behaviour: ``datetime.now().astimezone().strftime(...)`` returns ``"20260101_000000"``.
    Not exercised: the real clock.
    Scope: function.
    """
    frozen = mocker.patch(f"{_MODULE}.datetime", autospec=True)
    frozen.now.return_value.astimezone.return_value.strftime.return_value = "20260101_000000"
    return frozen


@pytest.fixture
def mock_dependency_graph_cls(mocker: MockerFixture) -> Any:
    """Provide a mock of ``DependencyGraph``.

    Replaces: upgradable.installer_upgradable.DependencyGraph.
    Kind: mock.
    Behaviour: ``get_transitive_dependencies`` returns an empty list unless the test overrides it.
    Not exercised: dependency resolution.
    Scope: function.
    """
    graph_cls = mocker.patch(f"{_MODULE}.DependencyGraph", autospec=True)
    graph_cls.return_value.get_transitive_dependencies.return_value = []
    return graph_cls


@pytest.fixture
def stub_uncommitted_changes(mocker: MockerFixture) -> Any:
    """Provide a stub of ``format_uncommitted_changes``.

    Replaces: upgradable.installer_upgradable.format_uncommitted_changes.
    Kind: stub.
    Behaviour: returns ``"Uncommitted changes: README"``.
    Not exercised: the real message wording.
    Scope: function.
    """
    return mocker.patch(
        f"{_MODULE}.format_uncommitted_changes", autospec=True, return_value="Uncommitted changes: README"
    )


@pytest.fixture
def write_bundle_json(tmp_path: Path) -> Callable[[str | None], Path]:
    """Return a factory writing the installed ``bundle.json``.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``write_bundle_json("2025.03.0016")`` writes the descriptor of the installed bundle ``ev-basic``
        (``None`` writes nothing).
    Not exercised: bundles with products.
    Scope: function.
    """

    def _write(version: str | None) -> Path:
        path = tmp_path / "bundle.json"
        if version is not None:
            path.write_text(json.dumps({"name": "ev-basic", "version": version, "versions": []}), encoding="utf-8")
        return path

    return _write



@pytest.fixture
def git_check(tmp_path: Path, make_upgradable: Callable[..., InstallerUpgradable], make_installed: Callable[..., Any], mock_versioner: Any, stub_uncommitted_changes: Any) -> Callable[..., Any]:
    """Return a runner of ``_check_git_working_copy`` on the ``demo`` working copy in product mode.

    Replaces: nothing (uses the git versioner mock and the uncommitted-changes stub).
    Kind: data.
    Behaviour: ``git_check(branches=[...])`` sets the preferred branches, runs the check and returns
        ``(upgradable, problem)``.
    Not exercised: git itself.
    Scope: function.
    """

    def _run(branches: list[str] | None = None, **kwargs: Any) -> tuple[InstallerUpgradable, str | None]:
        upgradable = make_upgradable(product=kwargs.pop("product", "demo"), version="2026.01", **kwargs)
        upgradable._branches = ["release"] if branches is None else branches
        product = make_installed(("demo", "2025.03"))[0][1]
        return upgradable, upgradable._check_git_working_copy(tmp_path / "demo", product)

    return _run



@pytest.fixture
def applying(
    tmp_path: Path,
    make_upgradable: Callable[..., InstallerUpgradable],
    make_installed: Callable[..., Any],
    mock_local_copy_kind: Any,
    mock_build_downloadable: Any,
    mock_bundle_downloadable: Any,
    mock_shutil: Any,
    mock_datetime: Any,
    mock_dependency_graph_cls: Any,
    mocker: MockerFixture,
) -> Callable[..., InstallerUpgradable]:
    """Return a factory of upgrades ready to ``apply`` on a ``demo`` (+ ``other``) installer.

    Replaces: ``_checkout_branch`` and ``_remove_products_outside_target`` of the class under test.
    Kind: mock.
    Behaviour: ``applying(**kwargs)`` returns an upgrade whose branches are resolved to ``["release"]`` with
        installed ``demo`` and ``other``; both private steps are autospecced (``upgradable.checkout`` and
        ``upgradable.remove`` hold the mocks, ``remove`` returns ``None``).
    Not exercised: the checkout and removal themselves (covered by their own tests).
    Scope: function.
    """

    def _make(**kwargs: Any) -> InstallerUpgradable:
        entries = make_installed(("demo", "2025.03"), ("other", "2025.03"))
        upgradable = make_upgradable(**({"product": "demo", "version": "2026.01"} | kwargs))
        upgradable._entries = entries
        upgradable._branches = ["release"]
        upgradable.checkout = mocker.patch.object(InstallerUpgradable, "_checkout_branch", autospec=True)
        upgradable.remove = mocker.patch.object(
            InstallerUpgradable, "_remove_products_outside_target", autospec=True, return_value=None
        )
        return upgradable

    return _make
