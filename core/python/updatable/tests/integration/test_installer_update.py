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

AUTHOR = b"Tester <tester@example.com>"
VERSIONED_XML = '<product name="demo" version="2026.01" type="solution"/>'
UNVERSIONED_XML = '<product name="demo" type="solution"/>'
BRANCH = "release-2026.01-dev"


def _commit_all(repo: Repo, message: bytes) -> bytes:
    porcelain.add(repo, paths=".")
    return porcelain.commit(repo, message=message, author=AUTHOR, committer=AUTHOR)


def _make_upstream(path: Path, branch: str, description_xml: str = VERSIONED_XML) -> None:
    path.mkdir(parents=True)
    (path / "description.xml").write_text(description_xml, encoding="utf-8")
    (path / "README").write_text("a", encoding="utf-8")
    with porcelain.init(str(path)) as repo:
        repo.refs.set_symbolic_ref(b"HEAD", b"refs/heads/" + branch.encode())
        _commit_all(repo, b"initial")


def _clone(upstream: Path, target: Path, branch: str) -> None:
    ref = b"refs/heads/" + branch.encode()
    with porcelain.clone(str(upstream), str(target), branch=branch.encode()) as repo:
        repo.refs[ref] = repo.head()
        repo.refs.set_symbolic_ref(b"HEAD", ref)


def _commit_upstream(upstream: Path, branch: str) -> bytes:
    (upstream / "README").write_text("b", encoding="utf-8")
    with Repo(str(upstream)) as repo:
        commit = _commit_all(repo, b"upstream change")
        repo.refs[b"refs/heads/" + branch.encode()] = commit
    return commit


def _head(path: Path) -> bytes:
    with Repo(str(path)) as repo:
        return repo.head()


@dataclass
class Update:
    """Outcome of one InstallerUpdatable run."""

    failed: list[str]
    new_head: bytes = b""
    old_head: bytes = b""


@pytest.fixture
def installer(tmp_path: Path) -> Path:
    """Create an empty installer directory.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``<tmp_path>/installer`` exists and is empty.
    Not exercised: nothing.
    Scope: function.

    Returns:
        The installer directory.

    """
    path = tmp_path / "installer"
    path.mkdir()
    return path


@pytest.fixture
def run_update(installer: Path):  # noqa: ANN201
    """Run InstallerUpdatable on the installer directory.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``run_update()`` returns the list of failed product folders.
    Not exercised: nothing.
    Scope: function.

    Returns:
        The runner.

    """
    return lambda: InstallerUpdatable(installer_path=installer, storage_backend=StorageBackendEnum.NEXUS)()


# --- git working copies ---


@pytest.fixture
def feature_clone(tmp_path: Path, installer: Path, run_update) -> Update:  # noqa: ANN001
    """Update a clone sitting on a feature branch while upstream has a dev release branch commit.

    Replaces: nothing.
    Kind: data.
    Behaviour: clone ``demo`` on ``feature``; upstream ``release-2026.01-dev`` gets one commit.
    Not exercised: nothing.
    Scope: function.

    Returns:
        The update outcome.

    """
    upstream = tmp_path / "up"
    _make_upstream(upstream, "master")
    demo = installer / "demo"
    _clone(upstream, demo, "master")
    with Repo(str(demo)) as repo:
        repo.refs[b"refs/heads/feature"] = repo.head()
        repo.refs.set_symbolic_ref(b"HEAD", b"refs/heads/feature")
    new_head = _commit_upstream(upstream, BRANCH)
    return Update(failed=run_update(), new_head=new_head)


def test_update_valid_feature_branch_reports_no_failure(feature_clone: Update) -> None:
    assert compare("eq", feature_clone.failed, [])


def test_update_valid_feature_branch_moves_to_dev_release_branch(feature_clone: Update, installer: Path) -> None:
    assert compare("eq", DulwichVersioner().current_branch(installer / "demo"), BRANCH)


def test_update_valid_feature_branch_pulls_upstream_commit(feature_clone: Update, installer: Path) -> None:
    assert compare("eq", _head(installer / "demo"), feature_clone.new_head)


def test_update_valid_feature_branch_updates_files(feature_clone: Update, installer: Path) -> None:
    assert compare("eq", (installer / "demo" / "README").read_text(encoding="utf-8"), "b")


@pytest.fixture
def prod_clone(tmp_path: Path, installer: Path, run_update) -> Update:  # noqa: ANN001
    """Update a clone already on the prod release branch.

    Replaces: nothing.
    Kind: data.
    Behaviour: clone ``demo`` on ``release-2026.01``; upstream gets one commit there.
    Not exercised: nothing.
    Scope: function.

    Returns:
        The update outcome.

    """
    upstream = tmp_path / "up"
    _make_upstream(upstream, "release-2026.01")
    _clone(upstream, installer / "demo", "release-2026.01")
    new_head = _commit_upstream(upstream, "release-2026.01")
    return Update(failed=run_update(), new_head=new_head)


def test_update_valid_prod_branch_reports_no_failure(prod_clone: Update) -> None:
    assert compare("eq", prod_clone.failed, [])


def test_update_valid_prod_branch_is_kept(prod_clone: Update, installer: Path) -> None:
    assert compare("eq", DulwichVersioner().current_branch(installer / "demo"), "release-2026.01")


def test_update_valid_prod_branch_is_pulled(prod_clone: Update, installer: Path) -> None:
    assert compare("eq", _head(installer / "demo"), prod_clone.new_head)


@pytest.fixture
def dirty_and_clean(tmp_path: Path, installer: Path, run_update) -> Update:  # noqa: ANN001
    """Update two clones, one holding a tracked local modification.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``dirty`` has a modified README; ``demo`` is clean; upstream gets one commit.
    Not exercised: nothing.
    Scope: function.

    Returns:
        The update outcome (``old_head`` is the dirty clone's head before the update).

    """
    upstream = tmp_path / "up"
    _make_upstream(upstream, BRANCH)
    _clone(upstream, installer / "dirty", BRANCH)
    _clone(upstream, installer / "demo", BRANCH)
    (installer / "dirty" / "README").write_text("a-local", encoding="utf-8")
    old_head = _head(installer / "dirty")
    new_head = _commit_upstream(upstream, BRANCH)
    return Update(failed=run_update(), new_head=new_head, old_head=old_head)


def test_update_valid_dirty_clone_is_reported_failed(dirty_and_clean: Update) -> None:
    assert compare("eq", dirty_and_clean.failed, ["dirty"])


def test_update_valid_dirty_clone_keeps_local_change(dirty_and_clean: Update, installer: Path) -> None:
    assert compare("eq", (installer / "dirty" / "README").read_text(encoding="utf-8"), "a-local")


def test_update_valid_dirty_clone_is_not_pulled(dirty_and_clean: Update, installer: Path) -> None:
    assert compare("eq", _head(installer / "dirty"), dirty_and_clean.old_head)


def test_update_valid_clean_clone_is_pulled_despite_dirty_one(dirty_and_clean: Update, installer: Path) -> None:
    assert compare("eq", _head(installer / "demo"), dirty_and_clean.new_head)


@pytest.fixture
def untracked_clone(tmp_path: Path, installer: Path, run_update) -> Update:  # noqa: ANN001
    """Update a clone holding an untracked file.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``demo/notes.txt`` is untracked; upstream gets one commit.
    Not exercised: nothing.
    Scope: function.

    Returns:
        The update outcome.

    """
    upstream = tmp_path / "up"
    _make_upstream(upstream, BRANCH)
    _clone(upstream, installer / "demo", BRANCH)
    (installer / "demo" / "notes.txt").write_text("mine", encoding="utf-8")
    new_head = _commit_upstream(upstream, BRANCH)
    return Update(failed=run_update(), new_head=new_head)


def test_update_valid_untracked_file_does_not_block_update(untracked_clone: Update) -> None:
    assert compare("eq", untracked_clone.failed, [])


def test_update_valid_untracked_file_clone_is_pulled(untracked_clone: Update, installer: Path) -> None:
    assert compare("eq", _head(installer / "demo"), untracked_clone.new_head)


def test_update_valid_untracked_file_is_kept(untracked_clone: Update, installer: Path) -> None:
    assert compare("eq", (installer / "demo" / "notes.txt").read_text(encoding="utf-8"), "mine")


@pytest.fixture
def detached_unversioned(tmp_path: Path, installer: Path, run_update) -> Update:  # noqa: ANN001
    """Update a detached clone whose description has no version.

    Replaces: nothing.
    Kind: data.
    Behaviour: HEAD of ``demo`` holds a commit id; no branch can be chosen.
    Not exercised: nothing.
    Scope: function.

    Returns:
        The update outcome (``old_head`` is the head before the update).

    """
    upstream = tmp_path / "up"
    _make_upstream(upstream, "master", UNVERSIONED_XML)
    demo = installer / "demo"
    _clone(upstream, demo, "master")
    head = _head(demo)
    (demo / ".git" / "HEAD").write_text(head.decode() + "\n", encoding="utf-8")
    return Update(failed=run_update(), old_head=head)


def test_update_invalid_detached_head_without_version_is_reported_failed(detached_unversioned: Update) -> None:
    assert compare("eq", detached_unversioned.failed, ["demo"])


def test_update_invalid_detached_head_without_version_keeps_head(detached_unversioned: Update, installer: Path) -> None:
    assert compare("eq", _head(installer / "demo"), detached_unversioned.old_head)


# --- storage artifacts ---


def _write_download(path: Path, commit: str) -> None:
    path.mkdir(parents=True, exist_ok=True)
    product = Product(name="acme", build=Build(branch=BRANCH, commit=commit))
    (path / "description.xml").write_text('<product name="acme"/>', encoding="utf-8")
    (path / "description.json").write_text(json.dumps(product.to_json()), encoding="utf-8")


@pytest.fixture
def make_provider(mocker: MockerFixture):  # noqa: ANN201
    """Patch the storage provider with a fake that writes the artifact it is told to.

    Replaces: updatable.installer_updatable.build_storage_provider.
    Kind: fake.
    Behaviour: ``make_provider(commit, latest_commit=None)`` returns a provider whose artifact holds ``commit``; ``get_latest_build`` returns ``latest_commit`` (``None`` = nothing published).
    Not exercised: the real storage download.
    Scope: function.

    Returns:
        The provider factory.

    """

    def _make(commit: str, latest_commit: str | None = None):  # noqa: ANN202
        provider = mocker.NonCallableMagicMock(spec_set=["get_latest_build", "clone_and_checkout"])
        provider.get_latest_build.return_value = (
            None if latest_commit is None else Build(branch=BRANCH, commit=latest_commit)
        )
        provider.clone_and_checkout.side_effect = lambda _name, target, **_kwargs: _write_download(Path(target), commit)
        mocker.patch("updatable.installer_updatable.build_storage_provider", autospec=True, return_value=provider)
        return provider

    return _make


@pytest.fixture
def acme(installer: Path) -> Path:
    """Create an installed storage product at commit ``old`` holding a ``marker`` file.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``installer/acme`` with description files and ``marker`` = ``stale``.
    Not exercised: nothing.
    Scope: function.

    Returns:
        The product folder.

    """
    path = installer / "acme"
    _write_download(path, "old")
    (path / "marker").write_text("stale", encoding="utf-8")
    return path


def test_update_valid_new_artifact_reports_no_failure(acme: Path, make_provider, run_update) -> None:
    make_provider("new")

    assert compare("eq", run_update(), [])


def test_update_valid_new_artifact_requests_build_branch(acme: Path, make_provider, run_update) -> None:
    provider = make_provider("new")

    run_update()

    assert compare("eq", provider.clone_and_checkout.call_args.kwargs["branch"], BRANCH)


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


@pytest.fixture
def bundle_install(installer: Path, mocker: MockerFixture, run_update):  # noqa: ANN001, ANN201
    """Update an installer cached from a bundle.

    Replaces: updatable.installer_updatable.build_configured_storage, find_latest_bundle_name, BundleDownloadable, build_storage_provider.
    Kind: mock.
    Behaviour: the latest bundle is ``ev-basic-2025.03.0017``; returns the patched collaborators and the failed list.
    Not exercised: bundle storage and download.
    Scope: function.

    Returns:
        A namespace of results and patched collaborators.

    """
    bundle = {"name": "ev-basic", "version": "2025.03.0016", "versions": []}
    (installer / "bundle.json").write_text(json.dumps(bundle), encoding="utf-8")
    _write_download(installer / "acme", "old")
    namespace = mocker.NonCallableMagicMock(spec_set=["storage", "find_latest", "downloadable", "provider", "failed"])
    namespace.storage = mocker.patch("updatable.installer_updatable.build_configured_storage", autospec=True)
    namespace.find_latest = mocker.patch(
        "updatable.installer_updatable.find_latest_bundle_name", autospec=True, return_value="ev-basic-2025.03.0017"
    )
    namespace.downloadable = mocker.patch("updatable.installer_updatable.BundleDownloadable", autospec=True)
    namespace.provider = mocker.patch("updatable.installer_updatable.build_storage_provider", autospec=True)
    namespace.failed = run_update()
    return namespace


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
