"""Tests for upgradable.installer_upgradable (collaborators mocked; real git scenarios live in tests/integration)."""

import dataclasses
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from downloadable.product_downloadable import LOCAL_BUILD, LOCAL_GIT_WORKING_COPY, LOCAL_SYMLINK
from git.versioner.errors import DetachedHeadError, VersionerError
from storage.base import StorageBackendEnum
from upgradable.errors import UpgradeError
from upgradable.installer_upgradable import InstallerUpgradable, UpgradeOutcome, _preferred_branches
from utils.utils_for_unit_tests import compare
from utils.version import Version

_BUNDLE_2026 = {"name": "ev", "version": "2026.01.0003", "versions": [{"name": "acme"}, {"name": "site"}]}


# --- _preferred_branches ---
@pytest.mark.parametrize(
    "branch, release, expected",
    [
        pytest.param(None, "release", ["release"], id="no-branch"),
        pytest.param("", "release", ["release"], id="empty-branch"),
        pytest.param("KB-1", "release", ["KB-1", "release"], id="branch-first"),
        pytest.param("release", "release", ["release"], id="duplicates-removed"),
    ],
)
def test_preferredbranches_valid_orders_branch_then_release(branch: str | None, release: str, expected: list[str]) -> None:
    assert compare("eq", _preferred_branches(branch, release), expected)


# --- UpgradeOutcome ---
def test_upgradeoutcome_valid_is_frozen() -> None:
    outcome = UpgradeOutcome(added=[], removed=[], moved_dir=None)

    with pytest.raises(dataclasses.FrozenInstanceError):
        outcome.added = ["x"]  # type: ignore[misc]


# --- __init__ ---
@pytest.mark.parametrize(
    "attribute, expected",
    [
        ("product", None),
        ("version", None),
        ("bundle", None),
        ("branch", None),
        ("provider", ()),
        ("force", False),
        ("verbose", False),
        ("target", ""),
        ("notes", []),
    ],
)
def test_installerupgradable_valid_defaults(make_upgradable: Callable[..., InstallerUpgradable], attribute: str, expected: Any) -> None:
    assert compare("eq", getattr(make_upgradable(), attribute), expected)


@pytest.mark.parametrize(
    "attribute, value",
    [
        ("product", "demo"),
        ("version", "2026.01"),
        ("bundle", "ev-2026.01.0003"),
        ("branch", "KB-1"),
        ("provider", ("nexus",)),
        ("force", True),
        ("verbose", True),
    ],
)
def test_installerupgradable_valid_stores_options(
    make_upgradable: Callable[..., InstallerUpgradable], attribute: str, value: Any
) -> None:
    assert compare("eq", getattr(make_upgradable(**{attribute: value}), attribute), value)


def test_installerupgradable_valid_stores_paths_and_backend(tmp_path: Path, make_upgradable: Callable[..., InstallerUpgradable]) -> None:
    upgradable = make_upgradable()

    assert compare("eq", (upgradable.installer_path, upgradable.storage_backend), (tmp_path, StorageBackendEnum.NEXUS))


# --- _product_mode ---
@pytest.mark.parametrize(
    "kwargs, expected",
    [
        pytest.param({"product": "p"}, True, id="product"),
        pytest.param({"product": "p", "bundle": "b"}, False, id="bundle-wins"),
        pytest.param({}, False, id="neither"),
    ],
)
def test_productmode_valid_requires_a_product_without_bundle(
    make_upgradable: Callable[..., InstallerUpgradable], kwargs: dict[str, str], expected: bool
) -> None:
    assert compare("eq", make_upgradable(**kwargs)._product_mode, expected)


# --- check: product mode ---
def test_check_valid_returns_nothing_for_an_upgradable_product(
    make_upgradable: Callable[..., InstallerUpgradable],
    make_installed: Callable[..., Any],
    mock_local_copy_kind: Any,
    stub_version_to_branch: Any,
) -> None:
    make_installed(("demo", "2025.03"))

    assert compare("is", make_upgradable(product="demo", version="2026.01").check(), None)


@pytest.mark.parametrize(
    "version, branch, expected",
    [
        pytest.param("2026.01", None, "product demo 2026.01 (branch release-2026.01-dev)", id="release-branch"),
        pytest.param("2026.01-dev", None, "product demo 2026.01 (branch release-2026.01-dev-dev)", id="dev-suffix-stripped-from-shown-version"),
        pytest.param("2026.01", "KB-1", "product demo 2026.01 (branch KB-1)", id="explicit-branch"),
    ],
)
def test_check_valid_describes_the_product_target(
    make_upgradable: Callable[..., InstallerUpgradable],
    make_installed: Callable[..., Any],
    mock_local_copy_kind: Any,
    stub_version_to_branch: Any,
    version: str,
    branch: str | None,
    expected: str,
) -> None:
    make_installed(("demo", "2025.03"))
    upgradable = make_upgradable(product="demo", version=version, branch=branch)

    upgradable.check()

    assert compare("eq", upgradable.target, expected)


@pytest.mark.parametrize(
    "installed, version, message",
    [
        pytest.param([("demo", "2025.03")], "abc", r"Invalid version 'abc'", id="invalid-version"),
        pytest.param([("other", "2025.03")], "2026.01", r"Product 'demo' is not installed in", id="not-installed"),
        pytest.param(
            [("demo", "2026.01")], "2026.01", r"'demo' is at version 2026\.01: 2026\.01 is not newer", id="not-newer"
        ),
        pytest.param(
            [("demo", "2026.02")], "2026.01", r"'demo' is at version 2026\.02: 2026\.01 is not newer", id="older"
        ),
    ],
)
def test_check_invalid_reports_product_target_problems(
    make_upgradable: Callable[..., InstallerUpgradable],
    make_installed: Callable[..., Any],
    mock_local_copy_kind: Any,
    stub_version_to_branch: Any,
    installed: list[tuple[str, str]],
    version: str,
    message: str,
) -> None:
    make_installed(*installed)

    with pytest.raises(UpgradeError, match=message):
        make_upgradable(product="demo", version=version).check()


def test_check_valid_accepts_an_installed_product_without_version(
    make_upgradable: Callable[..., InstallerUpgradable],
    make_installed: Callable[..., Any],
    mock_local_copy_kind: Any,
    stub_version_to_branch: Any,
) -> None:
    make_installed(("demo", None))

    assert compare("is", make_upgradable(product="demo", version="2026.01").check(), None)


# --- check: bundle mode ---
def test_check_valid_describes_the_bundle_target(
    make_upgradable: Callable[..., InstallerUpgradable],
    make_installed: Callable[..., Any],
    mock_local_copy_kind: Any,
    stub_version_to_branch: Any,
    mock_storage: Any,
) -> None:
    mock_storage.get.return_value = json.dumps(_BUNDLE_2026)
    upgradable = make_upgradable(bundle="ev-2026.01.0003")

    upgradable.check()

    assert compare("eq", upgradable.target, "bundle ev-2026.01.0003 (branch release-2026.01-dev)")


def test_check_valid_reads_the_bundle_descriptor_from_the_bundles_storage(
    make_upgradable: Callable[..., InstallerUpgradable],
    make_installed: Callable[..., Any],
    mock_local_copy_kind: Any,
    stub_version_to_branch: Any,
    mock_storage: Any,
) -> None:
    mock_storage.get.return_value = json.dumps(_BUNDLE_2026)

    make_upgradable(bundle="ev-2026.01.0003").check()

    mock_storage.get.assert_called_once_with("ev-2026.01.0003.json")


def test_check_valid_opens_the_bundles_storage_of_the_backend(
    make_upgradable: Callable[..., InstallerUpgradable],
    make_installed: Callable[..., Any],
    mock_local_copy_kind: Any,
    stub_version_to_branch: Any,
    mock_storage: Any,
) -> None:
    mock_storage.get.return_value = json.dumps(_BUNDLE_2026)

    make_upgradable(bundle="ev-2026.01.0003").check()

    mock_storage.factory.assert_called_once_with("nexus", area="bundles")


def test_check_valid_looks_up_the_latest_bundle_of_the_installed_name(
    make_upgradable: Callable[..., InstallerUpgradable],
    make_installed: Callable[..., Any],
    mock_local_copy_kind: Any,
    stub_version_to_branch: Any,
    mock_storage: Any,
    mock_find_latest_bundle_name: Any,
    write_bundle_json: Callable[[str | None], Path],
) -> None:
    write_bundle_json("2025.03.0016")
    mock_storage.get.return_value = json.dumps(_BUNDLE_2026)

    make_upgradable(version="2026.01-dev").check()

    mock_find_latest_bundle_name.assert_called_once_with(mock_storage, "ev-basic", Version.parse("2026.01"))


def test_check_valid_reads_the_latest_bundle_descriptor(
    make_upgradable: Callable[..., InstallerUpgradable],
    make_installed: Callable[..., Any],
    mock_local_copy_kind: Any,
    stub_version_to_branch: Any,
    mock_storage: Any,
    mock_find_latest_bundle_name: Any,
    write_bundle_json: Callable[[str | None], Path],
) -> None:
    write_bundle_json("2025.03.0016")
    mock_storage.get.return_value = json.dumps(_BUNDLE_2026)

    make_upgradable(version="2026.01").check()

    mock_storage.get.assert_called_once_with("ev-2026.01.0003.json")


@pytest.mark.parametrize(
    "installed_bundle, bundle, find_error, storage_content, message",
    [
        pytest.param(None, None, None, None, r"No 'bundle\.json' in .*not a bundle install", id="not-a-bundle-install"),
        pytest.param("2025.03.0016", None, ValueError("no bundle 2026.01"), None, r"no bundle 2026\.01", id="no-latest-bundle"),
        pytest.param(None, "ev-1", None, None, r"Bundle 'ev-1' was not found in storage", id="bundle-not-in-storage"),
        pytest.param(
            "2026.01.0001", "ev-2026.01.0003", None, json.dumps(_BUNDLE_2026),
            r"Bundle ev-2026\.01\.0003 is not newer than the installed ev-basic 2026\.01", id="not-newer",
        ),
    ],
)
def test_check_invalid_reports_bundle_target_problems(
    make_upgradable: Callable[..., InstallerUpgradable],
    make_installed: Callable[..., Any],
    mock_local_copy_kind: Any,
    stub_version_to_branch: Any,
    mock_storage: Any,
    mock_find_latest_bundle_name: Any,
    write_bundle_json: Callable[[str | None], Path],
    installed_bundle: str | None,
    bundle: str | None,
    find_error: Exception | None,
    storage_content: str | None,
    message: str,
) -> None:
    write_bundle_json(installed_bundle)
    mock_find_latest_bundle_name.side_effect = find_error
    mock_storage.get.return_value = storage_content

    with pytest.raises(UpgradeError, match=message):
        make_upgradable(bundle=bundle, version="2026.01").check()


# --- check: local copies ---
@pytest.mark.parametrize("kind", [LOCAL_SYMLINK, LOCAL_BUILD])
def test_check_invalid_refuses_symlinks_and_local_builds_without_force(
    make_upgradable: Callable[..., InstallerUpgradable],
    make_installed: Callable[..., Any],
    mock_local_copy_kind: Any,
    stub_version_to_branch: Any,
    kind: str,
) -> None:
    make_installed(("demo", "2025.03"), ("linked", "2025.03"))
    mock_local_copy_kind.kinds["linked"] = kind

    with pytest.raises(UpgradeError, match=rf"Installer is not ready for the upgrade:\n  - linked: {kind} cannot be upgraded"):
        make_upgradable(product="demo", version="2026.01").check()


@pytest.mark.parametrize("kind", [LOCAL_SYMLINK, LOCAL_BUILD])
def test_check_valid_keeps_symlinks_and_local_builds_with_force(
    make_upgradable: Callable[..., InstallerUpgradable],
    make_installed: Callable[..., Any],
    mock_local_copy_kind: Any,
    stub_version_to_branch: Any,
    kind: str,
) -> None:
    make_installed(("demo", "2025.03"), ("linked", "2025.03"))
    mock_local_copy_kind.kinds["linked"] = kind
    upgradable = make_upgradable(product="demo", version="2026.01", force=True)

    upgradable.check()

    assert compare("eq", upgradable.notes, [f"linked: {kind} kept as is (--force)"])


def test_check_invalid_reports_the_problem_of_a_git_working_copy(
    make_upgradable: Callable[..., InstallerUpgradable],
    make_installed: Callable[..., Any],
    mock_local_copy_kind: Any,
    stub_version_to_branch: Any,
    mock_versioner: Any,
    stub_uncommitted_changes: Any,
) -> None:
    make_installed(("demo", "2025.03"))
    mock_local_copy_kind.kinds["demo"] = LOCAL_GIT_WORKING_COPY
    mock_versioner.status.return_value.changed = ["README"]

    with pytest.raises(UpgradeError, match=r"  - demo: Uncommitted changes: README"):
        make_upgradable(product="demo", version="2026.01").check()


def test_check_valid_resets_notes_and_resolved_branches(
    make_upgradable: Callable[..., InstallerUpgradable],
    make_installed: Callable[..., Any],
    mock_local_copy_kind: Any,
    stub_version_to_branch: Any,
) -> None:
    make_installed(("demo", "2025.03"))
    upgradable = make_upgradable(product="demo", version="2026.01")
    upgradable.notes = ["old"]

    upgradable.check()

    assert compare("eq", upgradable.notes, [])


# --- _is_upgraded_git_copy ---
@pytest.mark.parametrize(
    "kwargs, bundle_products, name, expected",
    [
        pytest.param({"product": "p"}, None, "any", True, id="product-mode"),
        pytest.param({}, {"a"}, "a", True, id="in-bundle"),
        pytest.param({}, {"a"}, "b", False, id="outside-bundle"),
        pytest.param({}, None, "a", False, id="bundle-unresolved"),
    ],
)
def test_isupgradedgitcopy_valid_tells_whether_the_copy_moves(
    make_upgradable: Callable[..., InstallerUpgradable],
    make_installed: Callable[..., Any],
    kwargs: dict[str, str],
    bundle_products: set[str] | None,
    name: str,
    expected: bool,
) -> None:
    upgradable = make_upgradable(**kwargs)
    upgradable._bundle_products = bundle_products
    product = make_installed((name, None))[0][1]

    assert compare("eq", upgradable._is_upgraded_git_copy(product), expected)


# --- _check_git_working_copy ---
def test_checkgitworkingcopy_valid_reports_uncommitted_changes(git_check: Callable[..., Any], mock_versioner: Any) -> None:
    mock_versioner.status.return_value.changed = ["README"]

    assert compare("eq", git_check()[1], "Uncommitted changes: README")


@pytest.mark.parametrize("error", [VersionerError("boom"), ValueError("boom"), OSError("boom")])
def test_checkgitworkingcopy_valid_reports_git_errors(git_check: Callable[..., Any], mock_versioner: Any, error: Exception) -> None:
    mock_versioner.fetch.side_effect = error

    assert compare("eq", git_check()[1], "boom")


def test_checkgitworkingcopy_valid_remembers_the_versioner_of_a_clean_copy(tmp_path: Path, git_check: Callable[..., Any], mock_versioner: Any) -> None:
    upgradable, _ = git_check(branches=[])

    assert compare("is", upgradable._versioners[tmp_path / "demo"], mock_versioner)


def test_checkgitworkingcopy_valid_does_not_fetch_without_target_branches(git_check: Callable[..., Any], mock_versioner: Any) -> None:
    git_check(branches=[])

    mock_versioner.fetch.assert_not_called()


def test_checkgitworkingcopy_valid_fetches_before_listing_branches(tmp_path: Path, git_check: Callable[..., Any], mock_versioner: Any) -> None:
    git_check()

    mock_versioner.fetch.assert_called_once_with(tmp_path / "demo")


@pytest.mark.parametrize(
    "branches, remote, local, default, expected",
    [
        pytest.param(["release"], ["release"], [], None, ("release", True), id="on-origin"),
        pytest.param(["release"], [], ["release"], None, ("release", False), id="local-only"),
        pytest.param(["KB-1", "release"], ["release"], [], None, ("release", True), id="second-preferred-branch"),
        pytest.param(["release"], ["main"], [], "main", ("main", True), id="origin-default-branch"),
        pytest.param(["release"], ["master"], [], None, ("master", True), id="fallback-master"),
    ],
)
def test_checkgitworkingcopy_valid_resolves_the_branch_to_use(
    tmp_path: Path,
    git_check: Callable[..., Any],
    mock_versioner: Any,
    branches: list[str],
    remote: list[str],
    local: list[str],
    default: str | None,
    expected: tuple[str, bool],
) -> None:
    mock_versioner.list_remote_tracking_branches.return_value = remote
    mock_versioner.list_local_branches.return_value = local
    mock_versioner.default_remote_branch.return_value = default

    upgradable, _ = git_check(branches=branches)

    assert compare("eq", upgradable._git_branches[tmp_path / "demo"], expected)


@pytest.mark.parametrize(
    "branches, remote, local, default, expected",
    [
        pytest.param(["release"], ["release"], [], None, [], id="no-note-on-first-choice"),
        pytest.param(
            ["release"], [], ["release"], None,
            ["demo: branch 'release' is not on origin, it will not be pulled"], id="not-pulled",
        ),
        pytest.param(
            ["KB-1", "release"], ["release"], [], None,
            ["demo: branch 'KB-1' not found, using branch 'release'"], id="preferred-fallback",
        ),
        pytest.param(
            ["release"], ["main"], [], "main",
            ["demo: branch 'release' not found, using default branch 'main'"], id="default-fallback",
        ),
    ],
)
def test_checkgitworkingcopy_valid_notes_what_will_not_go_as_planned(
    git_check: Callable[..., Any],
    mock_versioner: Any,
    branches: list[str],
    remote: list[str],
    local: list[str],
    default: str | None,
    expected: list[str],
) -> None:
    mock_versioner.list_remote_tracking_branches.return_value = remote
    mock_versioner.list_local_branches.return_value = local
    mock_versioner.default_remote_branch.return_value = default

    upgradable, _ = git_check(branches=branches)

    assert compare("eq", upgradable.notes, expected)


def test_checkgitworkingcopy_valid_reports_missing_branches(git_check: Callable[..., Any]) -> None:
    expected = "none of the branches 'release', 'master' found locally or on origin"

    assert compare("eq", git_check()[1], expected)


def test_checkgitworkingcopy_valid_leaves_copies_outside_a_bundle_alone(
    git_check: Callable[..., Any], mock_versioner: Any
) -> None:
    git_check(product=None)

    mock_versioner.fetch.assert_not_called()


# --- apply ---
def test_apply_invalid_requires_a_checked_target(make_upgradable: Callable[..., InstallerUpgradable]) -> None:
    with pytest.raises(UpgradeError, match=r"run check\(\) first"):
        make_upgradable(product="demo", version="2026.01").apply()


def test_apply_valid_checks_out_git_working_copies_on_their_resolved_branch(
    tmp_path: Path, applying: Callable[..., InstallerUpgradable], mock_local_copy_kind: Any
) -> None:
    mock_local_copy_kind.kinds["demo"] = LOCAL_GIT_WORKING_COPY
    upgradable = applying()
    upgradable._git_branches[tmp_path / "demo"] = ("release", True)

    upgradable.apply()

    upgradable.checkout.assert_called_once_with(upgradable, tmp_path / "demo", "release", on_origin=True)


def test_apply_valid_leaves_unresolved_git_working_copies_alone(
    applying: Callable[..., InstallerUpgradable], mock_local_copy_kind: Any
) -> None:
    mock_local_copy_kind.kinds["demo"] = LOCAL_GIT_WORKING_COPY
    upgradable = applying()

    upgradable.apply()

    upgradable.checkout.assert_not_called()


def test_apply_valid_deletes_storage_downloads_before_downloading_again(
    tmp_path: Path, applying: Callable[..., InstallerUpgradable], mock_shutil: Any
) -> None:
    applying().apply()

    assert compare("eq", sorted(c.args[0] for c in mock_shutil.rmtree.call_args_list), [tmp_path / "demo", tmp_path / "other"])


def test_apply_valid_downloads_the_product_with_its_dependencies(
    tmp_path: Path, applying: Callable[..., InstallerUpgradable], mock_build_downloadable: Any
) -> None:
    applying(provider=("nexus",), verbose=True).apply()

    mock_build_downloadable.assert_called_once_with(
        product="demo",
        version="2026.01",
        bundle=None,
        installer_path=tmp_path,
        provider=("nexus",),
        storage_backend=StorageBackendEnum.NEXUS,
        include_dependencies=True,
        verbose=True,
    )


def test_apply_valid_runs_the_product_download(
    tmp_path: Path, applying: Callable[..., InstallerUpgradable], mock_build_downloadable: Any
) -> None:
    applying().apply()

    mock_build_downloadable.return_value.download.assert_called_once_with(tmp_path)


def test_apply_valid_downloads_the_bundle_in_bundle_mode(
    tmp_path: Path, applying: Callable[..., InstallerUpgradable], mock_bundle_downloadable: Any
) -> None:
    upgradable = applying(product=None, bundle="ev-2026.01.0003", version=None)
    upgradable._bundle_name = "ev-2026.01.0003"

    upgradable.apply()

    mock_bundle_downloadable.assert_called_once_with(
        storage_name=StorageBackendEnum.NEXUS,
        name="ev-2026.01.0003",
        installer_dir=tmp_path,
        verbose=False,
    )


def test_apply_valid_runs_the_bundle_download(
    tmp_path: Path, applying: Callable[..., InstallerUpgradable], mock_bundle_downloadable: Any
) -> None:
    applying(product=None, bundle="ev-1", version=None).apply()

    mock_bundle_downloadable.return_value.download.assert_called_once_with(tmp_path)


def test_apply_valid_removes_products_outside_the_target_with_the_timestamp(
    applying: Callable[..., InstallerUpgradable]
) -> None:
    upgradable = applying()

    upgradable.apply()

    upgradable.remove.assert_called_once_with(upgradable, "20260101_000000")


@pytest.mark.parametrize(
    "after, added, removed",
    [
        pytest.param(["demo", "other"], [], [], id="unchanged"),
        pytest.param(["demo", "newdep", "other"], ["newdep"], [], id="added"),
        pytest.param(["demo"], [], ["other"], id="removed"),
    ],
)
def test_apply_valid_reports_added_and_removed_products(
    applying: Callable[..., InstallerUpgradable], mock_installer_service: Any, after: list[str], added: list[str], removed: list[str]
) -> None:
    upgradable = applying()
    mock_installer_service.return_value.load_product_dirs.return_value = [(Path(name), None) for name in after]

    outcome = upgradable.apply()

    assert compare("eq", (outcome.added, outcome.removed), (added, removed))


def test_apply_valid_returns_the_folder_removed_working_copies_moved_to(
    tmp_path: Path, applying: Callable[..., InstallerUpgradable]
) -> None:
    upgradable = applying()
    upgradable.remove.return_value = tmp_path / ".removed_x"

    assert compare("eq", upgradable.apply().moved_dir, tmp_path / ".removed_x")


# --- _checkout_branch ---
@pytest.mark.parametrize("stored", [True, False])
def test_checkoutbranch_valid_uses_the_stored_versioner_else_builds_one(
    tmp_path: Path, make_upgradable: Callable[..., InstallerUpgradable], mock_versioner: Any, stored: bool
) -> None:
    upgradable = make_upgradable()
    upgradable._versioners = {tmp_path / "demo": mock_versioner} if stored else {}

    upgradable._checkout_branch(tmp_path / "demo", "release", on_origin=False)

    assert compare("eq", mock_versioner.factory.call_count, 0 if stored else 1)


@pytest.mark.parametrize(
    "current, error, checked_out",
    [
        pytest.param("old", None, True, id="other-branch"),
        pytest.param("release", None, False, id="already-on-branch"),
        pytest.param(None, DetachedHeadError("detached"), True, id="detached-head"),
    ],
)
def test_checkoutbranch_valid_checks_out_only_when_needed(
    tmp_path: Path,
    make_upgradable: Callable[..., InstallerUpgradable],
    mock_versioner: Any,
    current: str | None,
    error: Exception | None,
    checked_out: bool,
) -> None:
    mock_versioner.current_branch.return_value = current
    mock_versioner.current_branch.side_effect = error

    make_upgradable()._checkout_branch(tmp_path / "demo", "release", on_origin=False)

    assert compare("eq", mock_versioner.checkout.call_count, int(checked_out))


def test_checkoutbranch_valid_checks_out_the_requested_branch(
    tmp_path: Path, make_upgradable: Callable[..., InstallerUpgradable], mock_versioner: Any
) -> None:
    make_upgradable()._checkout_branch(tmp_path / "demo", "release", on_origin=False)

    mock_versioner.checkout.assert_called_once_with(tmp_path / "demo", "release")


def test_checkoutbranch_valid_pulls_a_branch_origin_has(
    tmp_path: Path, make_upgradable: Callable[..., InstallerUpgradable], mock_versioner: Any
) -> None:
    make_upgradable()._checkout_branch(tmp_path / "demo", "release", on_origin=True)

    mock_versioner.pull.assert_called_once_with(tmp_path / "demo", "release")


def test_checkoutbranch_valid_does_not_pull_a_local_only_branch(
    tmp_path: Path, make_upgradable: Callable[..., InstallerUpgradable], mock_versioner: Any
) -> None:
    make_upgradable()._checkout_branch(tmp_path / "demo", "release", on_origin=False)

    mock_versioner.pull.assert_not_called()


# --- _remove_products_outside_target ---
def test_removeproductsoutsidetarget_valid_builds_the_graph_of_installed_products(
    make_upgradable: Callable[..., InstallerUpgradable],
    make_installed: Callable[..., Any],
    mock_local_copy_kind: Any,
    mock_shutil: Any,
    mock_dependency_graph_cls: Any,
) -> None:
    entries = make_installed(("demo", "2026.01"))

    make_upgradable(product="demo")._remove_products_outside_target("ts")

    mock_dependency_graph_cls.assert_called_once_with([entries[0][1]])


def test_removeproductsoutsidetarget_valid_deletes_storage_downloads_outside_the_target(
    tmp_path: Path,
    make_upgradable: Callable[..., InstallerUpgradable],
    make_installed: Callable[..., Any],
    mock_local_copy_kind: Any,
    mock_shutil: Any,
    mock_dependency_graph_cls: Any,
) -> None:
    make_installed(("demo", "2026.01"), ("dep", "2026.01"), ("old", "2025.03"))
    mock_dependency_graph_cls.return_value.get_transitive_dependencies.return_value = ["dep"]

    make_upgradable(product="demo")._remove_products_outside_target("ts")

    mock_shutil.rmtree.assert_called_once_with(tmp_path / "old")


@pytest.mark.parametrize("kind", [LOCAL_SYMLINK, LOCAL_BUILD])
def test_removeproductsoutsidetarget_valid_keeps_symlinks_and_local_builds(
    make_upgradable: Callable[..., InstallerUpgradable],
    make_installed: Callable[..., Any],
    mock_local_copy_kind: Any,
    mock_shutil: Any,
    mock_dependency_graph_cls: Any,
    kind: str,
) -> None:
    make_installed(("demo", "2026.01"), ("local", "2025.03"))
    mock_local_copy_kind.kinds["local"] = kind

    make_upgradable(product="demo")._remove_products_outside_target("ts")

    mock_shutil.rmtree.assert_not_called()


def test_removeproductsoutsidetarget_valid_moves_git_working_copies_aside(
    tmp_path: Path,
    make_upgradable: Callable[..., InstallerUpgradable],
    make_installed: Callable[..., Any],
    mock_local_copy_kind: Any,
    mock_shutil: Any,
    mock_dependency_graph_cls: Any,
) -> None:
    make_installed(("demo", "2026.01"), ("gone", "2025.03"))
    mock_local_copy_kind.kinds["gone"] = LOCAL_GIT_WORKING_COPY

    make_upgradable(product="demo")._remove_products_outside_target("ts")

    assert compare("eq", (tmp_path / ".removed_ts" / "gone").is_dir(), True)


def test_removeproductsoutsidetarget_valid_returns_the_folder_of_moved_copies(
    tmp_path: Path,
    make_upgradable: Callable[..., InstallerUpgradable],
    make_installed: Callable[..., Any],
    mock_local_copy_kind: Any,
    mock_shutil: Any,
    mock_dependency_graph_cls: Any,
) -> None:
    make_installed(("demo", "2026.01"), ("gone", "2025.03"))
    mock_local_copy_kind.kinds["gone"] = LOCAL_GIT_WORKING_COPY

    assert compare("eq", make_upgradable(product="demo")._remove_products_outside_target("ts"), tmp_path / ".removed_ts")


def test_removeproductsoutsidetarget_valid_returns_none_when_nothing_was_moved(
    make_upgradable: Callable[..., InstallerUpgradable],
    make_installed: Callable[..., Any],
    mock_local_copy_kind: Any,
    mock_shutil: Any,
    mock_dependency_graph_cls: Any,
) -> None:
    make_installed(("demo", "2026.01"))

    assert compare("is", make_upgradable(product="demo")._remove_products_outside_target("ts"), None)


@pytest.mark.parametrize(
    "bundle_products, removed",
    [
        pytest.param({"acme"}, ["site"], id="outside-the-bundle"),
        pytest.param(None, ["acme", "site"], id="unresolved-bundle"),
    ],
)
def test_removeproductsoutsidetarget_valid_keeps_only_the_bundle_products_in_bundle_mode(
    tmp_path: Path,
    make_upgradable: Callable[..., InstallerUpgradable],
    make_installed: Callable[..., Any],
    mock_local_copy_kind: Any,
    mock_shutil: Any,
    bundle_products: set[str] | None,
    removed: list[str],
) -> None:
    make_installed(("acme", "2026.01"), ("site", "2025.03"))
    upgradable = make_upgradable(bundle="ev-1")
    upgradable._bundle_products = bundle_products

    upgradable._remove_products_outside_target("ts")

    assert compare("eq", sorted(c.args[0].name for c in mock_shutil.rmtree.call_args_list), removed)
