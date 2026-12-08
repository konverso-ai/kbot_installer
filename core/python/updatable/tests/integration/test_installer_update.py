"""Integration tests for InstallerUpdatable.

Git working copies are real dulwich clones of a local ``origin`` repository
under tmp_path, so checkout/fetch/pull run the actual code path without any
authentication.
"""

import json
from dataclasses import dataclass
from pathlib import Path

import pytest
from dulwich import porcelain
from dulwich.repo import Repo
from git.versioner.dulwich_versioner import DulwichVersioner
from pytest_mock import MockerFixture
from storage.base import StorageBackendEnum
from updatable.installer_updatable import InstallerUpdatable
from utils.product.build import Build
from utils.product.product import Product
from utils.utils_for_unit_tests import compare

# --- git working copies ---




def test_update_valid_feature_branch_reports_no_failure(feature_clone) -> None:
    assert compare("eq", feature_clone.failed, [])


def test_update_valid_feature_branch_moves_to_dev_release_branch(feature_clone, installer: Path) -> None:
    assert compare("eq", DulwichVersioner().current_branch(installer / "demo"), "release-2026.01-dev")


def test_update_valid_feature_branch_pulls_upstream_commit(head_of, feature_clone, installer: Path) -> None:
    assert compare("eq", head_of(installer / "demo"), feature_clone.new_head)


def test_update_valid_feature_branch_updates_files(feature_clone, installer: Path) -> None:
    assert compare("eq", (installer / "demo" / "README").read_text(encoding="utf-8"), "b")




def test_update_valid_prod_branch_reports_no_failure(prod_clone) -> None:
    assert compare("eq", prod_clone.failed, [])


def test_update_valid_prod_branch_is_kept(prod_clone, installer: Path) -> None:
    assert compare("eq", DulwichVersioner().current_branch(installer / "demo"), "release-2026.01")


def test_update_valid_prod_branch_is_pulled(head_of, prod_clone, installer: Path) -> None:
    assert compare("eq", head_of(installer / "demo"), prod_clone.new_head)




def test_update_valid_dirty_clone_is_reported_failed(dirty_and_clean) -> None:
    assert compare("eq", dirty_and_clean.failed, ["dirty"])


def test_update_valid_dirty_clone_keeps_local_change(dirty_and_clean, installer: Path) -> None:
    assert compare("eq", (installer / "dirty" / "README").read_text(encoding="utf-8"), "a-local")


def test_update_valid_dirty_clone_is_not_pulled(head_of, dirty_and_clean, installer: Path) -> None:
    assert compare("eq", head_of(installer / "dirty"), dirty_and_clean.old_head)


def test_update_valid_clean_clone_is_pulled_despite_dirty_one(head_of, dirty_and_clean, installer: Path) -> None:
    assert compare("eq", head_of(installer / "demo"), dirty_and_clean.new_head)




def test_update_valid_untracked_file_does_not_block_update(untracked_clone) -> None:
    assert compare("eq", untracked_clone.failed, [])


def test_update_valid_untracked_file_clone_is_pulled(head_of, untracked_clone, installer: Path) -> None:
    assert compare("eq", head_of(installer / "demo"), untracked_clone.new_head)


def test_update_valid_untracked_file_is_kept(untracked_clone, installer: Path) -> None:
    assert compare("eq", (installer / "demo" / "notes.txt").read_text(encoding="utf-8"), "mine")




def test_update_invalid_detached_head_without_version_is_reported_failed(detached_unversioned) -> None:
    assert compare("eq", detached_unversioned.failed, ["demo"])


def test_update_invalid_detached_head_without_version_keepshead_of(head_of, detached_unversioned, installer: Path) -> None:
    assert compare("eq", head_of(installer / "demo"), detached_unversioned.old_head)


# --- storage artifacts ---






def test_update_valid_new_artifact_reports_no_failure(acme: Path, make_provider, run_update) -> None:
    make_provider("new")

    assert compare("eq", run_update(), [])


def test_update_valid_new_artifact_requests_build_branch(acme: Path, make_provider, run_update) -> None:
    provider = make_provider("new")

    run_update()

    assert compare("eq", provider.clone_and_checkout.call_args.kwargs["branch"], "release-2026.01-dev")


def test_update_valid_new_artifact_replaces_whole_folder(acme: Path, make_provider, run_update) -> None:
    make_provider("new")

    run_update()

    assert compare("eq", (acme / "marker").exists(), False)


def test_update_valid_new_artifact_holds_new_commit(acme: Path, make_provider, run_update) -> None:
    make_provider("new")

    run_update()

    assert compare("eq", Product.from_json_file(acme / "description.json").build.commit, "new")


def test_update_valid_new_artifact_leaves_only_the_product(acme: Path, installer: Path, make_provider, run_update) -> None:
    make_provider("new")

    run_update()

    assert compare("eq", [p.name for p in installer.iterdir()], ["acme"])


def test_update_valid_same_commit_keeps_folder(acme: Path, make_provider, run_update) -> None:
    make_provider("old")

    run_update()

    assert compare("eq", (acme / "marker").read_text(encoding="utf-8"), "stale")


def test_update_valid_same_commit_leaves_only_the_product(acme: Path, installer: Path, make_provider, run_update) -> None:
    make_provider("old")

    run_update()

    assert compare("eq", [p.name for p in installer.iterdir()], ["acme"])


def test_update_valid_published_installed_commit_skips_download(acme: Path, make_provider, run_update) -> None:
    provider = make_provider("old", latest_commit="old")

    run_update()

    provider.clone_and_checkout.assert_not_called()


def test_update_valid_published_installed_commit_is_shown_up_to_date(
    acme: Path, make_provider, run_update, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("COLUMNS", "200")  # rich wraps captured output at 80 columns otherwise
    make_provider("old", latest_commit="old")

    run_update()

    # The in-progress line and its final row share a terminal line ('\r'): keep the final one.
    row = [line for line in capsys.readouterr().out.splitlines() if line.startswith("acme")][-1]
    assert compare("in", "Up to date", row)


def test_update_valid_published_newer_commit_is_downloaded(acme: Path, make_provider, run_update) -> None:
    make_provider("new", latest_commit="new")

    run_update()

    assert compare("eq", Product.from_json_file(acme / "description.json").build.commit, "new")


def test_update_invalid_failed_swap_is_reported_failed(acme: Path, installer: Path, make_provider, run_update, mocker: MockerFixture) -> None:
    make_provider("new")
    real_rename = Path.rename
    mocker.patch.object(Path, "rename", lambda self, target: _rename(real_rename, installer, self, target))

    assert compare("eq", run_update(), ["acme"])


def test_update_invalid_failed_swap_restores_previous_folder(
    acme: Path, installer: Path, make_provider, run_update, mocker: MockerFixture
) -> None:
    make_provider("new")
    real_rename = Path.rename
    mocker.patch.object(Path, "rename", lambda self, target: _rename(real_rename, installer, self, target))

    run_update()

    assert compare("eq", (acme / "marker").read_text(encoding="utf-8"), "stale")


def _rename(real_rename, installer: Path, source: Path, target: Path) -> Path:  # noqa: ANN001
    # Only the move of the downloaded folder fails, not the restore.
    if source.parent != installer and source.name == "acme":
        raise OSError("rename failed")
    return real_rename(source, target)


def test_update_valid_local_build_never_needs_storage(installer: Path, mocker: MockerFixture, run_update) -> None:
    local = installer / "local"
    local.mkdir()
    (local / "description.xml").write_text('<product name="local"/>', encoding="utf-8")
    build_provider = mocker.patch("updatable.installer_updatable.build_storage_provider", autospec=True)

    run_update()

    build_provider.assert_not_called()


# --- bundle install ---




def test_update_valid_bundle_reports_no_failure(bundle_install) -> None:
    assert compare("eq", bundle_install.failed, [])


def test_update_valid_bundle_opens_bundles_area(bundle_install) -> None:
    bundle_install.storage.assert_called_once_with("nexus", area="bundles")


def test_update_valid_bundle_looks_up_cached_bundle_name(bundle_install) -> None:
    assert compare("eq", bundle_install.find_latest.call_args.args[1], "ev-basic")


def test_update_valid_bundle_downloads_latest_bundle(bundle_install, installer: Path) -> None:
    bundle_install.downloadable.return_value.download.assert_called_once_with(installer)


def test_update_valid_bundle_skips_per_product_storage(bundle_install) -> None:
    bundle_install.provider.assert_not_called()
