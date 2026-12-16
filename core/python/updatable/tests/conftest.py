"""Fixtures for the unit tests of the updatable package."""

from pathlib import Path
from unittest.mock import NonCallableMagicMock, create_autospec

import pytest
from installable.workarea_installable import WorkareaInstallable
from pytest_mock import MockerFixture
from storage.base import StorageBackendEnum
from updatable.installer_updatable import InstallerUpdatable
import pytest_mock
from git.provider.storage_provider import StorageProvider
from git.versioner.base import VersionerBase
from git.versioner.pull_result import PullResult
from git.versioner.status import RepoStatus
from installer_support.installation_table import InstallationTable
from utils.product.build import Build
from utils.product.product import Product
from utils.version import Version

# --- strategies (strict / repair / interactive) ---


@pytest.fixture
def stub_workarea() -> NonCallableMagicMock:
    """Provide a duck-typed Workarea exposing only the roots.

    Replaces: nothing (the pydantic ``Workarea`` is replaced by a spec_set object).
    Kind: stub.
    Behaviour: ``work_root`` and ``installer_root`` are autospec ``Path`` instances; ``work_root.rglob`` returns ``["link"]``.
    Not exercised: the real Workarea validation (path resolution).
    Scope: function (tests mutate the mocks).

    Returns:
        The stub workarea.

    """
    work_root = create_autospec(Path, instance=True, spec_set=True)
    work_root.rglob.return_value = ["link"]
    installer_root = create_autospec(Path, instance=True, spec_set=True)
    workarea = NonCallableMagicMock(spec_set=["work_root", "installer_root"])
    workarea.work_root = work_root
    workarea.installer_root = installer_root
    return workarea


# --- installer_updatable ---


_MODULE = "updatable.installer_updatable"


@pytest.fixture
def mock_table() -> InstallationTable:
    """Provide an autospec InstallationTable.

    Replaces: installer_support.installation_table.InstallationTable (instance).
    Kind: mock.
    Behaviour: every method returns ``None``; calls are recorded.
    Not exercised: the rich console rendering.
    Scope: function (calls are asserted).

    Returns:
        The mock table.

    """
    return create_autospec(InstallationTable, instance=True, spec_set=True)


@pytest.fixture
def mock_table_cls(mocker: pytest_mock.MockerFixture, mock_table: InstallationTable) -> object:
    """Patch the InstallationTable class used by InstallerUpdatable.

    Replaces: updatable.installer_updatable.InstallationTable.
    Kind: mock.
    Behaviour: the class returns ``mock_table``.
    Not exercised: the real table.
    Scope: function.

    Returns:
        The patched class.

    """
    cls = mocker.patch(f"{_MODULE}.InstallationTable", autospec=True)
    cls.return_value = mock_table
    return cls


@pytest.fixture
def mock_service(mocker: pytest_mock.MockerFixture) -> object:
    """Patch InstallerService.

    Replaces: updatable.installer_updatable.InstallerService.
    Kind: stub.
    Behaviour: ``load_product_dirs()`` returns ``[]`` until a test overrides it.
    Not exercised: the discovery of product folders on disk.
    Scope: function.

    Returns:
        The patched class.

    """
    service = mocker.patch(f"{_MODULE}.InstallerService", autospec=True)
    service.return_value.load_product_dirs.return_value = []
    return service


@pytest.fixture
def mock_downloadable(mocker: pytest_mock.MockerFixture) -> object:
    """Patch ProductDownloadable (only ``local_copy_kind`` is used).

    Replaces: updatable.installer_updatable.ProductDownloadable.
    Kind: stub.
    Behaviour: ``local_copy_kind`` returns ``None`` until a test overrides it.
    Not exercised: the detection of git copies, symlinks and builds.
    Scope: function.

    Returns:
        The patched class.

    """
    cls = mocker.patch(f"{_MODULE}.ProductDownloadable", autospec=True)
    cls.local_copy_kind.return_value = None
    return cls


@pytest.fixture
def make_product():  # noqa: ANN201
    """Build a real Product data object.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``make_product(version="", branch="", commit="")`` returns a Product named ``demo``; a build is attached when ``branch`` is set.
    Not exercised: nothing.
    Scope: function.

    Returns:
        The product factory.

    """

    def _make(version: str = "", branch: str = "", commit: str = "") -> Product:
        build = Build(branch=branch, commit=commit) if branch else None
        return Product(name="demo", version=Version(version), build=build)

    return _make


@pytest.fixture
def mock_versioner(mocker: pytest_mock.MockerFixture) -> VersionerBase:
    """Patch the versioner factory and provide its versioner.

    Replaces: updatable.installer_updatable.add_versioner_for_repository_remote, updatable.installer_updatable.version_to_branch.
    Kind: mock.
    Behaviour: clean status, current branch ``master``, pull moves ``aaaaaaaaaaaa`` to ``bbbbbbbbbbbb``, ``select_branch`` picks ``dev-2026.01``, ``version_to_branch(v, env)`` returns ``<env>-<v>``.
    Not exercised: git operations.
    Scope: function (calls are asserted).

    Returns:
        The mock versioner.

    """
    versioner = create_autospec(VersionerBase, instance=True, spec_set=True)
    versioner.status.return_value = RepoStatus()
    versioner.current_branch.return_value = "master"
    versioner.select_branch.return_value = "dev-2026.01"
    versioner.pull.return_value = PullResult(old_commit_id="aaaaaaaaaaaa", new_commit_id="bbbbbbbbbbbb")
    mocker.patch(f"{_MODULE}.add_versioner_for_repository_remote", autospec=True, return_value=versioner)
    mocker.patch(f"{_MODULE}.version_to_branch", autospec=True, side_effect=lambda version, env="dev": f"{env}-{version}")
    return versioner


@pytest.fixture
def mock_build_provider(mocker: pytest_mock.MockerFixture) -> object:
    """Patch the storage provider factory.

    Replaces: updatable.installer_updatable.build_storage_provider.
    Kind: mock.
    Behaviour: returns an autospec StorageProvider whose ``get_latest_build`` returns ``None``.
    Not exercised: the real provider construction.
    Scope: function (calls are asserted).

    Returns:
        The patched factory.

    """
    provider = create_autospec(StorageProvider, instance=True, spec_set=True)
    provider.get_latest_build.return_value = None
    return mocker.patch(f"{_MODULE}.build_storage_provider", autospec=True, return_value=provider)


@pytest.fixture
def mock_provider(mock_build_provider: object) -> StorageProvider:
    """Provide the storage provider returned by the patched factory.

    Replaces: updatable.installer_updatable.build_storage_provider (through ``mock_build_provider``).
    Kind: mock.
    Behaviour: ``get_latest_build`` returns ``None``; ``clone_and_checkout`` writes nothing.
    Not exercised: the download from storage.
    Scope: function (calls are asserted).

    Returns:
        The mock provider.

    """
    return mock_build_provider.return_value


@pytest.fixture
def mock_product_cls(mocker: pytest_mock.MockerFixture) -> object:
    """Patch Product to control the description read after a download.

    Replaces: updatable.installer_updatable.Product.
    Kind: stub.
    Behaviour: ``from_json_file`` returns a product whose build commit is ``new``.
    Not exercised: parsing description.json.
    Scope: function.

    Returns:
        The patched class.

    """
    cls = mocker.patch(f"{_MODULE}.Product", autospec=True)
    cls.from_json_file.return_value = Product(name="demo", build=Build(branch="rel", commit="new"))
    return cls


@pytest.fixture
def make_download(mock_provider: StorageProvider):  # noqa: ANN201
    """Make the mock provider write a downloaded archive into the requested folder.

    Replaces: nothing (configures ``mock_provider.clone_and_checkout``).
    Kind: fake.
    Behaviour: ``make_download(xml=True, description=True)`` writes ``description.xml`` and/or ``description.json`` under the target folder.
    Not exercised: the real archive extraction.
    Scope: function.

    Returns:
        The configuration function.

    """

    def _configure(*, xml: bool = True, description: bool = True) -> None:
        def _clone(_name: str, target: Path, **_kwargs: object) -> None:
            Path(target).mkdir(parents=True)
            if xml:
                (Path(target) / "description.xml").write_text("<product/>", encoding="utf-8")
            if description:
                (Path(target) / "description.json").write_text("{}", encoding="utf-8")

        mock_provider.clone_and_checkout.side_effect = _clone

    return _configure


@pytest.fixture
def installed_product(tmp_path: Path) -> Path:
    """Create an installed storage product folder holding a ``marker`` file.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``<tmp_path>/demo`` with ``marker`` (content ``old``); the parent is the installer folder.
    Not exercised: nothing.
    Scope: function.

    Returns:
        The product folder.

    """
    path = tmp_path / "demo"
    path.mkdir()
    (path / "marker").write_text("old", encoding="utf-8")
    return path


@pytest.fixture
def fail_swap(mocker: pytest_mock.MockerFixture, installed_product: Path) -> None:
    """Make moving a downloaded product folder into place fail.

    Replaces: pathlib.Path.rename.
    Kind: fake.
    Behaviour: renaming a ``demo`` folder whose parent is not the installer folder raises ``OSError``; other renames work.
    Not exercised: real filesystem failures.
    Scope: function.
    """
    real_rename = Path.rename
    installer = installed_product.parent

    def _rename(self: Path, target: Path) -> Path:
        if self.parent != installer and self.name == "demo":
            raise OSError("rename failed")
        return real_rename(self, target)

    mocker.patch.object(Path, "rename", _rename)


# --- moved from test_installer_updatable.py ---


@pytest.fixture
def updatable(tmp_path: Path) -> InstallerUpdatable:
    return InstallerUpdatable(installer_path=tmp_path, storage_backend=StorageBackendEnum.NEXUS)


@pytest.fixture
def git_entries(mock_service, mock_downloadable, make_product, tmp_path: Path):  # noqa: ANN001, ANN201
    """Declare one product folder ``demo`` discovered by the installer service.

    Replaces: nothing (configures ``mock_service`` and ``mock_downloadable``).
    Kind: data.
    Behaviour: ``git_entries(kind)`` makes ``local_copy_kind`` return ``kind`` and returns the product folder.
    Not exercised: nothing.
    Scope: function.

    Returns:
        The configuration function.

    """

    def _configure(kind: str | None) -> Path:
        path = tmp_path / "demo"
        path.mkdir(exist_ok=True)
        mock_service.return_value.load_product_dirs.return_value = [(path, make_product())]
        mock_downloadable.local_copy_kind.return_value = kind
        return path

    return _configure


@pytest.fixture
def bundle_mocks(mocker: MockerFixture, tmp_path: Path):  # noqa: ANN201
    """Patch the bundle collaborators and write a cached ``bundle.json``.

    Replaces: updatable.installer_updatable.Bundle, build_configured_storage, find_latest_bundle_name, BundleDownloadable.
    Kind: mock.
    Behaviour: the cached bundle is ``ev-basic`` 2025.03.0016; the latest bundle is ``ev-basic-2025.03.0017``.
    Not exercised: bundle parsing, storage listing, bundle download.
    Scope: function.

    Returns:
        A namespace of the patched collaborators.

    """
    (tmp_path / "bundle.json").write_text("{}", encoding="utf-8")
    current = NonCallableMagicMock(spec_set=["name", "version"])
    current.name = "ev-basic"
    current.version = Version("2025.03.0016")
    bundle = mocker.patch(f"{_MODULE}.Bundle", autospec=True)
    bundle.from_json.return_value = current
    return NonCallableMagicMock(
        spec_set=["bundle", "storage", "find_latest", "downloadable", "current"],
        bundle=bundle,
        storage=mocker.patch(f"{_MODULE}.build_configured_storage", autospec=True),
        find_latest=mocker.patch(f"{_MODULE}.find_latest_bundle_name", autospec=True, return_value="ev-basic-2025.03.0017"),
        downloadable=mocker.patch(f"{_MODULE}.BundleDownloadable", autospec=True),
        current=current,
    )


# --- moved from test_workarea_updatable.py ---


@pytest.fixture
def mock_installable() -> WorkareaInstallable:
    """Provide an autospec WorkareaInstallable.

    Replaces: installable.workarea_installable.WorkareaInstallable (instance).
    Kind: mock.
    Behaviour: ``install()`` returns ``None``; ``workarea`` is the sentinel string ``"workarea"``.
    Not exercised: the real installation of the workarea.
    Scope: function (calls are asserted).

    Returns:
        The mock installable.

    """
    installable = create_autospec(WorkareaInstallable, instance=True)
    installable.workarea = "workarea"
    return installable


@pytest.fixture
def mock_add_updatable(mocker: MockerFixture):  # noqa: ANN201
    """Patch the strategy factory used by WorkareaUpdatable.

    Replaces: updatable.workarea_updatable.add_updatable.
    Kind: mock.
    Behaviour: returns a callable strategy mock.
    Not exercised: the strategy lookup by name.
    Scope: function (calls are asserted).

    Returns:
        The patched factory.

    """
    return mocker.patch("updatable.workarea_updatable.add_updatable", autospec=True)
