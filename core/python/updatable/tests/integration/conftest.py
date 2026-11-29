"""Fixtures for the integration tests of the updatable package (real files under tmp_path)."""

from pathlib import Path

import json
from dataclasses import dataclass

import pytest
from dulwich import porcelain
from dulwich.repo import Repo
from pytest_mock import MockerFixture
from storage.base import StorageBackendEnum
from updatable.installer_updatable import InstallerUpdatable
from utils.product.build import Build
from utils.product.product import Product
from installable.workarea_installable import WorkareaInstallable
from workarea.rule_action import RuleAction
from workarea.workarea import Workarea
from workarea.workarea_rule import WorkareaRule


@pytest.fixture
def make_workarea(tmp_path: Path):  # noqa: ANN201
    """Build a real Workarea rooted in tmp_path.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``make_workarea(products)`` returns a Workarea with one ``core`` LINK rule.
    Not exercised: nothing.
    Scope: function (files live under tmp_path).

    Returns:
        The workarea factory.

    """

    def _make(products: list[Path] | None = None) -> Workarea:
        return Workarea(
            installer_root=tmp_path / "installer",
            work_root=tmp_path / "work",
            products=products or [],
            rules=[WorkareaRule(source=Path("core"), action=RuleAction.LINK)],
        )

    return _make


@pytest.fixture
def make_installable(make_workarea):  # noqa: ANN001, ANN201
    """Build a real WorkareaInstallable.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``make_installable(products)`` wraps ``make_workarea(products)``.
    Not exercised: nothing.
    Scope: function.

    Returns:
        The installable factory.

    """
    return lambda products=None: WorkareaInstallable(workarea=make_workarea(products))


@pytest.fixture
def linked_tree(tmp_path: Path) -> Path:
    """Create a work root mixing product links, an external link, a broken link and a regular file.

    Replaces: nothing.
    Kind: data.
    Behaviour: product ``kbot`` is a symlink to a git copy; work links point into it.
    Not exercised: nothing.
    Scope: function.

    Returns:
        The work root.

    """
    git_copy = tmp_path / "git" / "kbot"
    git_copy.mkdir(parents=True)
    (git_copy / "mod.py").write_text("kbot")
    installer = tmp_path / "installer"
    installer.mkdir()
    (installer / "kbot").symlink_to(git_copy)
    external = tmp_path / "external.txt"
    external.write_text("external")
    work_root = tmp_path / "work"
    (work_root / "core").mkdir(parents=True)
    (work_root / "core" / "mod.py").symlink_to(installer / "kbot" / "mod.py")
    (work_root / "core" / "relative.py").symlink_to(Path("..") / ".." / "installer" / "kbot" / "mod.py")
    (work_root / "products").symlink_to(installer / "kbot")
    (work_root / "external_link").symlink_to(external)
    (work_root / "broken_link").symlink_to(tmp_path / "missing")
    (work_root / "core" / "local.py").write_text("local")
    return work_root


@pytest.fixture
def broken_work_root(tmp_path: Path) -> Path:
    """Create a work root holding one broken symlink.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``work/broken_link`` points to a missing target; ``work/stray.txt`` is a regular file.
    Not exercised: nothing.
    Scope: function.

    Returns:
        The work root.

    """
    work_root = tmp_path / "work"
    work_root.mkdir()
    (work_root / "broken_link").symlink_to(work_root / "does_not_exist")
    (work_root / "stray.txt").write_text("kept")
    return work_root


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


def _write_download(path: Path, commit: str) -> None:
    path.mkdir(parents=True, exist_ok=True)
    product = Product(name="acme", build=Build(branch=BRANCH, commit=commit))
    (path / "description.xml").write_text('<product name="acme"/>', encoding="utf-8")
    (path / "description.json").write_text(json.dumps(product.to_json()), encoding="utf-8")


@pytest.fixture
def head_of():  # noqa: ANN201
    """Read the HEAD commit of a git working copy.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``head_of(path)`` returns the HEAD commit id as bytes.
    Not exercised: nothing.
    Scope: function.

    Returns:
        The reader.

    """
    return _head


# --- moved from test_installer_update.py ---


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


# --- moved from test_workarea_update.py ---


@pytest.fixture
def mock_install(mocker: MockerFixture):  # noqa: ANN201
    """Skip the real WorkareaInstallable.install().

    Replaces: installable.workarea_installable.WorkareaInstallable.install.
    Kind: mock.
    Behaviour: returns ``None``.
    Not exercised: the workarea rules application (covered by installable tests).
    Scope: function.

    Returns:
        The patched method.

    """
    return mocker.patch.object(WorkareaInstallable, "install", autospec=True)
