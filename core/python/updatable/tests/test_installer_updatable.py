"""Tests for updatable.installer_updatable module."""

from pathlib import Path
from unittest.mock import NonCallableMagicMock, create_autospec

import pytest
from downloadable.product_downloadable import LOCAL_BUILD, LOCAL_GIT_WORKING_COPY, LOCAL_SYMLINK
from git.provider.errors import ProviderError
from git.versioner.base import VersionerBase
from git.versioner.errors import DetachedHeadError, VersionerError
from git.versioner.pull_result import PullResult
from git.versioner.status import RepoStatus
from pytest_mock import MockerFixture
from storage.base import StorageBackendEnum
from updatable.installer_updatable import (
    InstallerUpdatable,
    _branch_candidates,
    _select_target_branch,
    format_uncommitted_changes,
)
from utils.utils_for_unit_tests import compare
from utils.version import Version

_MODULE = "updatable.installer_updatable"


@pytest.fixture
def updatable(tmp_path: Path) -> InstallerUpdatable:
    return InstallerUpdatable(installer_path=tmp_path, storage_backend=StorageBackendEnum.NEXUS)


# --- format_uncommitted_changes ---


@pytest.mark.parametrize(
    ("changed", "expected"),
    [
        pytest.param(["a"], "Uncommitted changes: a", id="one"),
        pytest.param(list("abcde"), "Uncommitted changes: a, b, c, d, e", id="limit"),
        pytest.param(list("abcdefg"), "Uncommitted changes: a, b, c, d, e (+2 more)", id="truncated"),
    ],
)
def test_formatuncommittedchanges_valid_lists_paths(changed: list[str], expected: str) -> None:
    assert compare("eq", format_uncommitted_changes(changed), expected)


# --- _branch_candidates ---


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        pytest.param("", [], id="no-version"),
        pytest.param("2026.01", ["dev-2026.01", "prod-2026.01"], id="dev-then-prod"),
    ],
)
def test_branchcandidates_valid_version_branches(
    version: str, expected: list[str], mock_versioner: VersionerBase, make_product
) -> None:
    assert compare("eq", _branch_candidates(make_product(version=version)), expected)


def test_branchcandidates_valid_deduplicates_same_branch(mocker: MockerFixture, make_product) -> None:
    mocker.patch(f"{_MODULE}.version_to_branch", autospec=True, return_value="same")

    assert compare("eq", _branch_candidates(make_product(version="2026.01")), ["same"])


# --- _select_target_branch ---


@pytest.mark.parametrize(
    ("version", "current", "expected"),
    [
        pytest.param("", "feature", "feature", id="no-version-keeps-current"),
        pytest.param("2026.01", "dev-2026.01", "dev-2026.01", id="current-is-candidate"),
        pytest.param("2026.01", "feature", "dev-2026.01", id="selected-from-candidates"),
        pytest.param("2026.01", None, "dev-2026.01", id="detached-selected"),
    ],
)
def test_selecttargetbranch_valid_chooses_branch(
    version: str, current: str | None, expected: str, mock_versioner: VersionerBase, make_product, tmp_path: Path
) -> None:
    assert compare("eq", _select_target_branch(mock_versioner, tmp_path, make_product(version=version), current), expected)


@pytest.mark.parametrize(
    ("version", "selected"),
    [
        pytest.param("", None, id="detached-without-version"),
        pytest.param("2026.01", None, id="no-candidate-exists"),
    ],
)
def test_selecttargetbranch_invalid_raises_value_error(
    version: str, selected: str | None, mock_versioner: VersionerBase, make_product, tmp_path: Path
) -> None:
    mock_versioner.select_branch.return_value = selected

    with pytest.raises(ValueError):  # noqa: PT011
        _select_target_branch(mock_versioner, tmp_path, make_product(version=version), None)


# --- InstallerUpdatable.__init__ ---


@pytest.mark.parametrize(
    ("attribute", "expected"),
    [("verbose", False), ("storage_backend", StorageBackendEnum.NEXUS)],
)
def test_installerupdatable_valid_init_stores_arguments(
    attribute: str, expected: object, updatable: InstallerUpdatable
) -> None:
    assert compare("eq", getattr(updatable, attribute), expected)


def test_installerupdatable_valid_init_stores_installer_path(tmp_path: Path, updatable: InstallerUpdatable) -> None:
    assert compare("eq", updatable.installer_path, tmp_path)


# --- InstallerUpdatable.__call__ ---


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


@pytest.mark.parametrize(("updated", "expected"), [(True, []), (False, ["demo"])])
def test_installerupdatable_valid_call_reports_failed_git_copies(
    updated: bool, expected: list[str], updatable: InstallerUpdatable, git_entries, mock_table_cls, mocker: MockerFixture
) -> None:
    git_entries(LOCAL_GIT_WORKING_COPY)
    mocker.patch.object(InstallerUpdatable, "_update_git_repository", autospec=True, return_value=updated)

    assert compare("eq", updatable(), expected)


def test_installerupdatable_valid_call_bundle_updates_bundle(
    updatable: InstallerUpdatable, git_entries, mock_table_cls, mock_table, mocker: MockerFixture, tmp_path: Path
) -> None:
    git_entries(None)
    (tmp_path / "bundle.json").write_text("{}", encoding="utf-8")
    update_bundle = mocker.patch.object(InstallerUpdatable, "_update_bundle", autospec=True)

    updatable()

    update_bundle.assert_called_once_with(updatable, mock_table)


def test_installerupdatable_valid_call_bundle_skips_storage_loop(
    updatable: InstallerUpdatable, git_entries, mock_table_cls, mocker: MockerFixture, tmp_path: Path
) -> None:
    git_entries(None)
    (tmp_path / "bundle.json").write_text("{}", encoding="utf-8")
    mocker.patch.object(InstallerUpdatable, "_update_bundle", autospec=True)
    update_storage = mocker.patch.object(InstallerUpdatable, "_update_storage_artifact", autospec=True)

    updatable()

    update_storage.assert_not_called()


@pytest.mark.parametrize(("updated", "expected"), [(True, []), (False, ["demo"])])
def test_installerupdatable_valid_call_reports_failed_storage_artifacts(
    updated: bool, expected: list[str], updatable: InstallerUpdatable, git_entries, mock_table_cls, mocker: MockerFixture
) -> None:
    path = git_entries(None)
    (path / "description.json").write_text("{}", encoding="utf-8")
    mocker.patch.object(InstallerUpdatable, "_update_storage_artifact", autospec=True, return_value=updated)

    assert compare("eq", updatable(), expected)


def test_installerupdatable_valid_call_local_build_without_description_skips_storage(
    updatable: InstallerUpdatable, git_entries, mock_table_cls, mocker: MockerFixture
) -> None:
    git_entries(None)
    update_storage = mocker.patch.object(InstallerUpdatable, "_update_storage_artifact", autospec=True)

    updatable()

    update_storage.assert_not_called()


@pytest.mark.parametrize("kind", [LOCAL_SYMLINK, LOCAL_BUILD])
def test_installerupdatable_valid_call_reports_kept_local_copies(
    kind: str, updatable: InstallerUpdatable, git_entries, mock_table_cls, mock_table
) -> None:
    git_entries(kind)

    updatable()

    mock_table.complete_installation.assert_called_once_with(
        product_name="demo", provider_name="local", status="kept", details=f"Kept {kind}"
    )


def test_installerupdatable_valid_call_builds_table_from_verbose_flag(mock_table_cls, mock_service, tmp_path: Path) -> None:
    InstallerUpdatable(installer_path=tmp_path, storage_backend=StorageBackendEnum.NEXUS, verbose=True)()

    mock_table_cls.assert_called_once_with(verbose=True, show_unchanged=True)


# --- InstallerUpdatable._update_git_repository ---


def test_updategitrepository_valid_begins_installation(
    updatable: InstallerUpdatable, mock_versioner, mock_table, make_product, tmp_path: Path
) -> None:
    updatable._update_git_repository(tmp_path / "demo", make_product(), mock_table)  # noqa: SLF001

    mock_table.begin_installation.assert_called_once_with("demo")


def test_updategitrepository_valid_returns_true_on_success(
    updatable: InstallerUpdatable, mock_versioner, mock_table, make_product, tmp_path: Path
) -> None:
    assert compare("is", updatable._update_git_repository(tmp_path / "demo", make_product(), mock_table), True)  # noqa: SLF001


def test_updategitrepository_valid_pulls_current_branch_without_checkout(
    updatable: InstallerUpdatable, mock_versioner, mock_table, make_product, tmp_path: Path
) -> None:
    updatable._update_git_repository(tmp_path / "demo", make_product(), mock_table)  # noqa: SLF001

    mock_versioner.checkout.assert_not_called()


def test_updategitrepository_valid_checks_out_version_branch(
    updatable: InstallerUpdatable, mock_versioner, mock_table, make_product, tmp_path: Path
) -> None:
    path = tmp_path / "demo"

    updatable._update_git_repository(path, make_product(version="2026.01"), mock_table)  # noqa: SLF001

    mock_versioner.checkout.assert_called_once_with(path, "dev-2026.01")


def test_updategitrepository_valid_pulls_target_branch(
    updatable: InstallerUpdatable, mock_versioner, mock_table, make_product, tmp_path: Path
) -> None:
    path = tmp_path / "demo"

    updatable._update_git_repository(path, make_product(version="2026.01"), mock_table)  # noqa: SLF001

    mock_versioner.pull.assert_called_once_with(path, "dev-2026.01")


def test_updategitrepository_valid_detached_head_checks_out_version_branch(
    updatable: InstallerUpdatable, mock_versioner, mock_table, make_product, tmp_path: Path
) -> None:
    path = tmp_path / "demo"
    mock_versioner.current_branch.side_effect = DetachedHeadError("detached")

    updatable._update_git_repository(path, make_product(version="2026.01"), mock_table)  # noqa: SLF001

    mock_versioner.checkout.assert_called_once_with(path, "dev-2026.01")


def test_updategitrepository_valid_reports_moved_commits(
    updatable: InstallerUpdatable, mock_versioner, mock_table, make_product, tmp_path: Path
) -> None:
    updatable._update_git_repository(tmp_path / "demo", make_product(), mock_table)  # noqa: SLF001

    mock_table.complete_installation.assert_called_once_with(
        product_name="demo", provider_name="git", status="success", details="master aaaaaaaaaa → bbbbbbbbbb"
    )


def test_updategitrepository_valid_reports_up_to_date_branch(
    updatable: InstallerUpdatable, mock_versioner, mock_table, make_product, tmp_path: Path
) -> None:
    mock_versioner.pull.return_value = PullResult(old_commit_id="a", new_commit_id="a")

    updatable._update_git_repository(tmp_path / "demo", make_product(), mock_table)  # noqa: SLF001

    mock_table.complete_installation.assert_called_once_with(
        product_name="demo", provider_name="git", status="skipped", details="master already up to date"
    )


def test_updategitrepository_valid_uncommitted_changes_return_false(
    updatable: InstallerUpdatable, mock_versioner, mock_table, make_product, tmp_path: Path
) -> None:
    mock_versioner.status.return_value = RepoStatus(unstaged=["a.txt"])

    assert compare("is", updatable._update_git_repository(tmp_path / "demo", make_product(), mock_table), False)  # noqa: SLF001


def test_updategitrepository_valid_uncommitted_changes_are_reported(
    updatable: InstallerUpdatable, mock_versioner, mock_table, make_product, tmp_path: Path
) -> None:
    mock_versioner.status.return_value = RepoStatus(unstaged=["a.txt"])

    updatable._update_git_repository(tmp_path / "demo", make_product(), mock_table)  # noqa: SLF001

    mock_table.complete_installation.assert_called_once_with(
        product_name="demo", provider_name="git", status="error", error_message="Uncommitted changes: a.txt"
    )


def test_updategitrepository_valid_uncommitted_changes_are_not_fetched(
    updatable: InstallerUpdatable, mock_versioner, mock_table, make_product, tmp_path: Path
) -> None:
    mock_versioner.status.return_value = RepoStatus(unstaged=["a.txt"])

    updatable._update_git_repository(tmp_path / "demo", make_product(), mock_table)  # noqa: SLF001

    mock_versioner.fetch.assert_not_called()


@pytest.mark.parametrize("error", [VersionerError("boom"), OSError("boom")], ids=["versioner", "os"])
def test_updategitrepository_invalid_fetch_error_returns_false(
    error: Exception, updatable: InstallerUpdatable, mock_versioner, mock_table, make_product, tmp_path: Path
) -> None:
    mock_versioner.fetch.side_effect = error

    assert compare("is", updatable._update_git_repository(tmp_path / "demo", make_product(), mock_table), False)  # noqa: SLF001


def test_updategitrepository_invalid_no_branch_is_reported(
    updatable: InstallerUpdatable, mock_versioner, mock_table, make_product, tmp_path: Path
) -> None:
    mock_versioner.current_branch.side_effect = DetachedHeadError("detached")

    updatable._update_git_repository(tmp_path / "demo", make_product(), mock_table)  # noqa: SLF001

    mock_table.complete_installation.assert_called_once_with(
        product_name="demo",
        provider_name="git",
        status="error",
        error_message="Detached HEAD and no version in description.xml: cannot choose a branch",
    )


# --- InstallerUpdatable._update_storage_artifact ---


def test_updatestorageartifact_valid_begins_installation(
    updatable: InstallerUpdatable, mock_provider, mock_table, make_product, installed_product: Path
) -> None:
    updatable._update_storage_artifact(installed_product, make_product(), mock_table)  # noqa: SLF001

    mock_table.begin_installation.assert_called_once_with("demo")


def test_updatestorageartifact_invalid_without_build_branch_returns_false(
    updatable: InstallerUpdatable, mock_provider, mock_table, make_product, installed_product: Path
) -> None:
    assert compare("is", updatable._update_storage_artifact(installed_product, make_product(), mock_table), False)  # noqa: SLF001


def test_updatestorageartifact_invalid_without_build_branch_is_reported(
    updatable: InstallerUpdatable, mock_provider, mock_table, make_product, installed_product: Path
) -> None:
    updatable._update_storage_artifact(installed_product, make_product(), mock_table)  # noqa: SLF001

    mock_table.complete_installation.assert_called_once_with(
        product_name="demo",
        provider_name="storage",
        status="error",
        error_message="No build branch in description.json",
    )


def test_updatestorageartifact_valid_builds_provider_from_backend(
    updatable: InstallerUpdatable, mock_build_provider, mock_table, make_product, installed_product: Path
) -> None:
    updatable._update_storage_artifact(installed_product, make_product(branch="rel", commit="old"), mock_table)  # noqa: SLF001

    mock_build_provider.assert_called_once_with(StorageBackendEnum.NEXUS)


def test_updatestorageartifact_valid_reuses_cached_provider(
    updatable: InstallerUpdatable, mock_build_provider, mock_table, make_product, installed_product: Path
) -> None:
    updatable._storage_provider = mock_build_provider.return_value  # noqa: SLF001

    updatable._update_storage_artifact(installed_product, make_product(branch="rel", commit="old"), mock_table)  # noqa: SLF001

    mock_build_provider.assert_not_called()


def test_updatestorageartifact_valid_published_installed_commit_skips_download(
    updatable: InstallerUpdatable, mock_provider, mock_table, make_product, installed_product: Path
) -> None:
    mock_provider.get_latest_build.return_value = make_product(branch="rel", commit="old").build

    updatable._update_storage_artifact(installed_product, make_product(branch="rel", commit="old"), mock_table)  # noqa: SLF001

    mock_provider.clone_and_checkout.assert_not_called()


def test_updatestorageartifact_valid_published_installed_commit_is_reported_up_to_date(
    updatable: InstallerUpdatable, mock_provider, mock_table, make_product, installed_product: Path
) -> None:
    mock_provider.get_latest_build.return_value = make_product(branch="rel", commit="old").build

    updatable._update_storage_artifact(installed_product, make_product(branch="rel", commit="old"), mock_table)  # noqa: SLF001

    mock_table.complete_installation.assert_called_once_with(
        product_name="demo", provider_name="storage", status="skipped", details="rel already at old"
    )


def test_updatestorageartifact_valid_queries_latest_build_of_branch(
    updatable: InstallerUpdatable, mock_provider, mock_table, make_product, installed_product: Path
) -> None:
    updatable._update_storage_artifact(installed_product, make_product(branch="rel", commit="old"), mock_table)  # noqa: SLF001

    mock_provider.get_latest_build.assert_called_once_with("demo", "rel")


def test_updatestorageartifact_valid_downloads_branch_artifact(
    updatable: InstallerUpdatable, mock_provider, make_download, mock_product_cls, mock_table, make_product, installed_product: Path
) -> None:
    make_download()

    updatable._update_storage_artifact(installed_product, make_product(branch="rel", commit="old"), mock_table)  # noqa: SLF001

    mock_provider.clone_and_checkout.assert_called_once_with("demo", mock_provider.clone_and_checkout.call_args.args[1], branch="rel")


def test_updatestorageartifact_valid_new_commit_replaces_folder(
    updatable: InstallerUpdatable, make_download, mock_product_cls, mock_table, make_product, installed_product: Path
) -> None:
    make_download()

    updatable._update_storage_artifact(installed_product, make_product(branch="rel", commit="old"), mock_table)  # noqa: SLF001

    assert compare("eq", (installed_product / "marker").exists(), False)


def test_updatestorageartifact_valid_new_commit_returns_true(
    updatable: InstallerUpdatable, make_download, mock_product_cls, mock_table, make_product, installed_product: Path
) -> None:
    make_download()

    assert compare("is", updatable._update_storage_artifact(installed_product, make_product(branch="rel", commit="old"), mock_table), True)  # noqa: SLF001


def test_updatestorageartifact_valid_new_commit_leaves_no_temporary_folder(
    updatable: InstallerUpdatable, make_download, mock_product_cls, mock_table, make_product, installed_product: Path
) -> None:
    make_download()

    updatable._update_storage_artifact(installed_product, make_product(branch="rel", commit="old"), mock_table)  # noqa: SLF001

    assert compare("eq", [p.name for p in installed_product.parent.iterdir()], ["demo"])


def test_updatestorageartifact_valid_new_commit_is_reported(
    updatable: InstallerUpdatable, make_download, mock_product_cls, mock_table, make_product, installed_product: Path
) -> None:
    make_download()

    updatable._update_storage_artifact(installed_product, make_product(branch="rel", commit="old"), mock_table)  # noqa: SLF001

    mock_table.complete_installation.assert_called_once_with(
        product_name="demo", provider_name="storage", status="success", details="rel old → new"
    )


def test_updatestorageartifact_valid_download_without_description_json_replaces_folder(
    updatable: InstallerUpdatable, make_download, mock_product_cls, mock_table, make_product, installed_product: Path
) -> None:
    make_download(description=False)

    updatable._update_storage_artifact(installed_product, make_product(branch="rel", commit="old"), mock_table)  # noqa: SLF001

    mock_table.complete_installation.assert_called_once_with(
        product_name="demo", provider_name="storage", status="success", details="rel old → "
    )


def test_updatestorageartifact_valid_same_downloaded_commit_keeps_folder(
    updatable: InstallerUpdatable, make_download, mock_product_cls, mock_table, make_product, installed_product: Path
) -> None:
    make_download()

    updatable._update_storage_artifact(installed_product, make_product(branch="rel", commit="new"), mock_table)  # noqa: SLF001

    assert compare("eq", (installed_product / "marker").read_text(encoding="utf-8"), "old")


def test_updatestorageartifact_valid_same_downloaded_commit_is_reported_up_to_date(
    updatable: InstallerUpdatable, make_download, mock_product_cls, mock_table, make_product, installed_product: Path
) -> None:
    make_download()

    updatable._update_storage_artifact(installed_product, make_product(branch="rel", commit="new"), mock_table)  # noqa: SLF001

    mock_table.complete_installation.assert_called_once_with(
        product_name="demo", provider_name="storage", status="skipped", details="rel already at new"
    )


def test_updatestorageartifact_invalid_archive_without_description_xml_is_reported(
    updatable: InstallerUpdatable, make_download, mock_product_cls, mock_table, make_product, installed_product: Path
) -> None:
    make_download(xml=False)

    updatable._update_storage_artifact(installed_product, make_product(branch="rel", commit="old"), mock_table)  # noqa: SLF001

    mock_table.complete_installation.assert_called_once_with(
        product_name="demo",
        provider_name="storage",
        status="error",
        error_message="Downloaded archive has no description.xml",
    )


def test_updatestorageartifact_invalid_provider_error_returns_false(
    updatable: InstallerUpdatable, mock_provider, mock_table, make_product, installed_product: Path
) -> None:
    mock_provider.get_latest_build.side_effect = ProviderError("boom")

    assert compare("is", updatable._update_storage_artifact(installed_product, make_product(branch="rel", commit="old"), mock_table), False)  # noqa: SLF001


def test_updatestorageartifact_invalid_failed_swap_restores_previous_folder(
    updatable: InstallerUpdatable, make_download, mock_product_cls, fail_swap, mock_table, make_product, installed_product: Path
) -> None:
    make_download()

    updatable._update_storage_artifact(installed_product, make_product(branch="rel", commit="old"), mock_table)  # noqa: SLF001

    assert compare("eq", (installed_product / "marker").read_text(encoding="utf-8"), "old")


# --- InstallerUpdatable._report_up_to_date / _report_error ---


def test_reportuptodate_valid_returns_true(mock_table, tmp_path: Path) -> None:
    assert compare("is", InstallerUpdatable._report_up_to_date(mock_table, tmp_path / "demo", "rel", "0123456789abc"), True)  # noqa: SLF001


def test_reporterror_valid_returns_false(mock_table, tmp_path: Path) -> None:
    assert compare("is", InstallerUpdatable._report_error(mock_table, tmp_path / "demo", "git", "boom"), False)  # noqa: SLF001


def test_reporterror_valid_records_error_row(mock_table, tmp_path: Path) -> None:
    InstallerUpdatable._report_error(mock_table, tmp_path / "demo", "git", "boom")  # noqa: SLF001

    mock_table.complete_installation.assert_called_once_with(
        product_name="demo", provider_name="git", status="error", error_message="boom"
    )


# --- InstallerUpdatable._update_bundle ---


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


def test_updatebundle_valid_opens_bundles_area_of_backend(
    updatable: InstallerUpdatable, bundle_mocks, mock_table
) -> None:
    updatable._update_bundle(mock_table)  # noqa: SLF001

    bundle_mocks.storage.assert_called_once_with("nexus", area="bundles")


def test_updatebundle_valid_looks_up_latest_bundle_of_same_version_line(
    updatable: InstallerUpdatable, bundle_mocks, mock_table
) -> None:
    updatable._update_bundle(mock_table)  # noqa: SLF001

    bundle_mocks.find_latest.assert_called_once_with(bundle_mocks.storage.return_value, "ev-basic", bundle_mocks.current.version)


def test_updatebundle_valid_builds_downloadable_for_latest_bundle(
    updatable: InstallerUpdatable, bundle_mocks, mock_table, tmp_path: Path
) -> None:
    updatable._update_bundle(mock_table)  # noqa: SLF001

    bundle_mocks.downloadable.assert_called_once_with(
        storage_name=StorageBackendEnum.NEXUS, name="ev-basic-2025.03.0017", installer_dir=tmp_path, table=mock_table
    )


def test_updatebundle_valid_downloads_into_installer_path(
    updatable: InstallerUpdatable, bundle_mocks, mock_table, tmp_path: Path
) -> None:
    updatable._update_bundle(mock_table)  # noqa: SLF001

    bundle_mocks.downloadable.return_value.download.assert_called_once_with(tmp_path)
