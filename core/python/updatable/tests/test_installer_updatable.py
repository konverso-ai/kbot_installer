"""Tests for InstallerUpdatable.

Git working copies are real dulwich clones of a local ``origin`` repository,
so checkout/fetch/pull run the actual code path without any authentication.
"""

import json
from pathlib import Path
from unittest.mock import ANY, MagicMock, patch

import pytest
from dulwich import porcelain
from dulwich.repo import Repo

from git.provider.errors import ProviderError
from git.versioner.dulwich_versioner import DulwichVersioner
from storage.base import StorageBackendEnum
from updatable.installer_updatable import InstallerUpdatable
from utils.product.build import Build
from utils.product.product import Product
from utils.utils_for_unit_tests import compare

AUTHOR = b"Tester <tester@example.com>"
VERSIONED_XML = '<product name="demo" version="2026.01" type="solution"/>'
UNVERSIONED_XML = '<product name="demo" type="solution"/>'


def _commit_all(repo: Repo, message: bytes) -> bytes:
    """Stage everything and commit."""
    porcelain.add(repo, paths=".")
    return porcelain.commit(repo, message=message, author=AUTHOR, committer=AUTHOR)


def _make_upstream(path: Path, branch: str, description_xml: str = VERSIONED_XML) -> None:
    """Create an upstream repository with an initial commit on branch."""
    path.mkdir(parents=True)
    (path / "description.xml").write_text(description_xml, encoding="utf-8")
    (path / "README").write_text("a", encoding="utf-8")
    with porcelain.init(str(path)) as repo:
        repo.refs.set_symbolic_ref(b"HEAD", b"refs/heads/" + branch.encode())
        _commit_all(repo, b"initial")


def _clone(upstream: Path, target: Path, branch: str) -> None:
    """Clone upstream on branch, with a local branch tracking it."""
    ref = b"refs/heads/" + branch.encode()
    with porcelain.clone(str(upstream), str(target), branch=branch.encode()) as repo:
        repo.refs[ref] = repo.head()
        repo.refs.set_symbolic_ref(b"HEAD", ref)


def _commit_upstream(upstream: Path, branch: str) -> bytes:
    """Commit a README change upstream and point branch at it."""
    (upstream / "README").write_text("b", encoding="utf-8")
    with Repo(str(upstream)) as repo:
        commit = _commit_all(repo, b"upstream change")
        repo.refs[b"refs/heads/" + branch.encode()] = commit
    return commit


def _head(path: Path) -> bytes:
    with Repo(str(path)) as repo:
        return repo.head()


def _updatable(installer: Path) -> InstallerUpdatable:
    return InstallerUpdatable(installer_path=installer, storage_backend=StorageBackendEnum.NEXUS)


@pytest.fixture
def installer(tmp_path: Path) -> Path:
    """Create an empty installer directory."""
    path = tmp_path / "installer"
    path.mkdir()
    return path


class TestGitWorkingCopies:
    """Git working copies are moved to their version branch and pulled."""

    def test_feature_branch_moves_to_dev_release_branch(self, tmp_path: Path, installer: Path) -> None:
        """A clone on an unrelated branch is checked out on the dev release branch, then pulled."""
        upstream = tmp_path / "up"
        _make_upstream(upstream, "master")
        demo = installer / "demo"
        _clone(upstream, demo, "master")
        with Repo(str(demo)) as repo:
            repo.refs[b"refs/heads/feature"] = repo.head()
            repo.refs.set_symbolic_ref(b"HEAD", b"refs/heads/feature")
        new_head = _commit_upstream(upstream, "release-2026.01-dev")

        failed = _updatable(installer)()

        assert compare("eq", failed, [])
        assert compare("eq", DulwichVersioner().current_branch(demo), "release-2026.01-dev")
        assert compare("eq", _head(demo), new_head)
        assert compare("eq", (demo / "README").read_text(encoding="utf-8"), "b")

    def test_prod_release_branch_is_kept_and_pulled(self, tmp_path: Path, installer: Path) -> None:
        """A clone already on the prod release branch stays on it and gets the upstream commit."""
        upstream = tmp_path / "up"
        _make_upstream(upstream, "release-2026.01")
        demo = installer / "demo"
        _clone(upstream, demo, "release-2026.01")
        new_head = _commit_upstream(upstream, "release-2026.01")

        failed = _updatable(installer)()

        assert compare("eq", failed, [])
        assert compare("eq", DulwichVersioner().current_branch(demo), "release-2026.01")
        assert compare("eq", _head(demo), new_head)

    def test_dirty_repository_is_skipped_and_others_updated(self, tmp_path: Path, installer: Path) -> None:
        """A tracked modification fails that product only; the other clone is still pulled."""
        upstream = tmp_path / "up"
        _make_upstream(upstream, "release-2026.01-dev")
        dirty = installer / "dirty"
        clean = installer / "demo"
        _clone(upstream, dirty, "release-2026.01-dev")
        _clone(upstream, clean, "release-2026.01-dev")
        (dirty / "README").write_text("a-local", encoding="utf-8")
        old_dirty_head = _head(dirty)
        new_head = _commit_upstream(upstream, "release-2026.01-dev")

        failed = _updatable(installer)()

        assert compare("eq", failed, ["dirty"])
        assert compare("eq", (dirty / "README").read_text(encoding="utf-8"), "a-local")
        assert compare("eq", _head(dirty), old_dirty_head)
        assert compare("eq", _head(clean), new_head)

    def test_untracked_file_does_not_block_update(self, tmp_path: Path, installer: Path) -> None:
        """Untracked files are not uncommitted changes: the clone is updated."""
        upstream = tmp_path / "up"
        _make_upstream(upstream, "release-2026.01-dev")
        demo = installer / "demo"
        _clone(upstream, demo, "release-2026.01-dev")
        (demo / "notes.txt").write_text("mine", encoding="utf-8")
        new_head = _commit_upstream(upstream, "release-2026.01-dev")

        failed = _updatable(installer)()

        assert compare("eq", failed, [])
        assert compare("eq", _head(demo), new_head)
        assert compare("eq", (demo / "notes.txt").read_text(encoding="utf-8"), "mine")

    def test_detached_head_without_version_fails(self, tmp_path: Path, installer: Path) -> None:
        """Without a version nor a current branch, no branch can be chosen."""
        upstream = tmp_path / "up"
        _make_upstream(upstream, "master", UNVERSIONED_XML)
        demo = installer / "demo"
        _clone(upstream, demo, "master")
        head = _head(demo)
        (demo / ".git" / "HEAD").write_text(head.decode() + "\n", encoding="utf-8")

        failed = _updatable(installer)()

        assert compare("eq", failed, ["demo"])
        assert compare("eq", _head(demo), head)


class TestStorageArtifacts:
    """Storage downloads are replaced by the latest artifact of their branch."""

    @staticmethod
    def _write_download(path: Path, commit: str) -> None:
        path.mkdir(parents=True, exist_ok=True)
        product = Product(name="acme", build=Build(branch="release-2026.01-dev", commit=commit))
        (path / "description.xml").write_text('<product name="acme"/>', encoding="utf-8")
        (path / "description.json").write_text(json.dumps(product.to_json()), encoding="utf-8")

    def _provider_writing(self, commit: str, latest_commit: str | None = None) -> MagicMock:
        """Build a provider whose artifact holds commit.

        latest_commit is the commit published next to the artifact, None when
        no description is published (the commit is then read after download).
        """
        provider = MagicMock()
        provider.get_latest_build.return_value = (
            None if latest_commit is None else Build(branch="release-2026.01-dev", commit=latest_commit)
        )

        def _clone(_name: str, target: Path, **_kwargs: object) -> None:
            self._write_download(Path(target), commit)

        provider.clone_and_checkout.side_effect = _clone
        return provider

    def test_new_commit_replaces_folder(self, installer: Path) -> None:
        """A newer artifact replaces the whole product folder."""
        acme = installer / "acme"
        self._write_download(acme, "old")
        (acme / "marker").write_text("stale", encoding="utf-8")
        provider = self._provider_writing("new")

        with patch("updatable.installer_updatable.build_storage_provider", return_value=provider):
            failed = _updatable(installer)()

        assert compare("eq", failed, [])
        assert compare("eq", provider.clone_and_checkout.call_args.kwargs["branch"], "release-2026.01-dev")
        assert compare("eq", (acme / "marker").exists(), False)
        assert compare("eq", Product.from_json_file(acme / "description.json").build.commit, "new")
        assert compare("eq", [p.name for p in installer.iterdir()], ["acme"])

    def test_same_commit_keeps_folder(self, installer: Path) -> None:
        """An artifact at the installed commit leaves the folder untouched."""
        acme = installer / "acme"
        self._write_download(acme, "old")
        (acme / "marker").write_text("kept", encoding="utf-8")

        with patch(
            "updatable.installer_updatable.build_storage_provider",
            return_value=self._provider_writing("old"),
        ):
            failed = _updatable(installer)()

        assert compare("eq", failed, [])
        assert compare("eq", (acme / "marker").read_text(encoding="utf-8"), "kept")
        assert compare("eq", [p.name for p in installer.iterdir()], ["acme"])

    def test_published_installed_commit_skips_download(
        self, installer: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A latest artifact published at the installed commit is not downloaded and is shown up to date."""
        monkeypatch.setenv("COLUMNS", "200")  # rich wraps captured output at 80 columns otherwise
        acme = installer / "acme"
        self._write_download(acme, "old")
        provider = self._provider_writing("old", latest_commit="old")

        with patch("updatable.installer_updatable.build_storage_provider", return_value=provider):
            failed = _updatable(installer)()

        assert compare("eq", failed, [])
        provider.get_latest_build.assert_called_once_with("acme", "release-2026.01-dev")
        provider.clone_and_checkout.assert_not_called()
        assert compare("eq", [p.name for p in installer.iterdir()], ["acme"])
        # The in-progress line and its final row share a terminal line ('\r'): keep the final one.
        row = [line for line in capsys.readouterr().out.splitlines() if line.startswith("acme")][-1]
        assert "Up to date" in row
        assert "release-2026.01-dev already at old" in row

    def test_published_newer_commit_is_downloaded(self, installer: Path) -> None:
        """A latest artifact published at another commit is downloaded."""
        acme = installer / "acme"
        self._write_download(acme, "old")
        provider = self._provider_writing("new", latest_commit="new")

        with patch("updatable.installer_updatable.build_storage_provider", return_value=provider):
            failed = _updatable(installer)()

        assert compare("eq", failed, [])
        assert compare("eq", Product.from_json_file(acme / "description.json").build.commit, "new")

    def test_failed_swap_restores_previous_folder(self, installer: Path) -> None:
        """When the new folder cannot be moved into place, the previous one is restored."""
        acme = installer / "acme"
        self._write_download(acme, "old")
        (acme / "marker").write_text("kept", encoding="utf-8")
        real_rename = Path.rename

        def _rename(self: Path, target: Path) -> Path:
            # Only the move of the downloaded folder fails, not the restore.
            if self.parent != installer and self.name == "acme":
                raise OSError("rename failed")
            return real_rename(self, target)

        with (
            patch("updatable.installer_updatable.build_storage_provider", return_value=self._provider_writing("new")),
            patch.object(Path, "rename", _rename),
        ):
            failed = _updatable(installer)()

        assert compare("eq", failed, ["acme"])
        assert compare("eq", (acme / "marker").read_text(encoding="utf-8"), "kept")
        assert compare("eq", Product.from_json_file(acme / "description.json").build.commit, "old")
        assert compare("eq", [p.name for p in installer.iterdir()], ["acme"])

    def test_local_build_never_needs_storage(self, installer: Path) -> None:
        """A manual build (no description.json) is kept without building a storage provider."""
        local = installer / "local"
        local.mkdir()
        (local / "description.xml").write_text('<product name="local"/>', encoding="utf-8")

        with patch("updatable.installer_updatable.build_storage_provider") as build_provider:
            failed = _updatable(installer)()

        assert compare("eq", failed, [])
        build_provider.assert_not_called()


class TestBundleInstall:
    """A bundle install moves to the latest bundle of the same major.minor."""

    def test_bundle_downloads_latest_bundle(self, installer: Path) -> None:
        """The latest bundle is downloaded and the per-product storage loop is not run."""
        bundle = {"name": "ev-basic", "version": "2025.03.0016", "versions": []}
        (installer / "bundle.json").write_text(json.dumps(bundle), encoding="utf-8")
        TestStorageArtifacts._write_download(installer / "acme", "old")  # noqa: SLF001

        with (
            patch("updatable.installer_updatable.build_configured_storage") as build_storage,
            patch(
                "updatable.installer_updatable.find_latest_bundle_name",
                return_value="ev-basic-2025.03.0017",
            ) as find_latest,
            patch("updatable.installer_updatable.BundleDownloadable") as bundle_downloadable,
            patch("updatable.installer_updatable.build_storage_provider") as build_provider,
        ):
            failed = _updatable(installer)()

        assert compare("eq", failed, [])
        build_storage.assert_called_once_with("nexus", area="bundles")
        assert compare("eq", find_latest.call_args.args[1], "ev-basic")
        bundle_downloadable.assert_called_once_with(
            storage_name=StorageBackendEnum.NEXUS,
            name="ev-basic-2025.03.0017",
            installer_dir=installer,
            table=ANY,
        )
        bundle_downloadable.return_value.download.assert_called_once_with(installer)
        build_provider.assert_not_called()


def _write_storage_product(path: Path, commit: str, parents: tuple[str, ...] = ()) -> None:
    """Write a storage download of product path.name declaring parents."""
    path.mkdir(parents=True, exist_ok=True)
    parents_xml = "".join(f'<parent name="{parent}"/>' for parent in parents)
    (path / "description.xml").write_text(
        f'<product name="{path.name}" version="2026.01"><parents>{parents_xml}</parents></product>', encoding="utf-8"
    )
    product = Product(name=path.name, build=Build(branch="release-2026.01-dev", commit=commit))
    (path / "description.json").write_text(json.dumps(product.to_json()), encoding="utf-8")


def _storage_serving(published: dict[str, tuple[str, tuple[str, ...]]]) -> MagicMock:
    """Build a storage provider serving the published (commit, parents) of each product name."""
    provider = MagicMock()
    provider.get_name.return_value = "storage"
    provider.get_latest_build.return_value = None

    def _clone(name: str, target: Path, **_kwargs: object) -> None:
        if name not in published:
            msg = f"404 Not Found: {name}"
            raise ProviderError(msg)
        _write_storage_product(Path(target), *published[name])

    provider.clone_and_checkout.side_effect = _clone
    return provider


def _folders(installer: Path) -> list[str]:
    return sorted(p.name for p in installer.iterdir() if not p.name.startswith("."))


class TestDependencyChanges:
    """Update follows the parents the products declare."""

    def test_new_parents_are_downloaded_on_the_dependent_branch(self, installer: Path) -> None:
        """A parent gained by an updated product is downloaded, with its own parents."""
        _write_storage_product(installer / "acme", "old", ("kbot",))
        _write_storage_product(installer / "kbot", "k1")
        provider = _storage_serving({
            "acme": ("new", ("kbot", "newdep")),
            "kbot": ("k1", ()),
            "newdep": ("n1", ("grand",)),
            "grand": ("g1", ()),
        })
        updatable = _updatable(installer)

        with patch("updatable.installer_updatable.build_storage_provider", return_value=provider):
            failed = updatable()

        assert compare("eq", failed, [])
        assert compare("eq", updatable.added, ["grand", "newdep"])
        assert compare("eq", updatable.removed, [])
        assert compare("eq", _folders(installer), ["acme", "grand", "kbot", "newdep"])
        branches = {
            c.args[0]: c.kwargs["branch"]
            for c in provider.clone_and_checkout.call_args_list
            if c.args[0] in {"newdep", "grand"}
        }
        assert compare("eq", branches, {"newdep": "release-2026.01-dev", "grand": "release-2026.01-dev"})

    def test_parent_missing_from_storage_fails_then_is_retried(self, installer: Path) -> None:
        """A parent absent from storage fails the update, and the next update downloads it."""
        _write_storage_product(installer / "acme", "old")
        published: dict[str, tuple[str, tuple[str, ...]]] = {"acme": ("new", ("newdep",))}
        updatable = _updatable(installer)

        with patch("updatable.installer_updatable.build_storage_provider", return_value=_storage_serving(published)):
            failed = updatable()

        assert compare("eq", failed, ["newdep"])
        assert compare("eq", updatable.added, [])
        assert compare("eq", (installer / "newdep").exists(), False)

        published["newdep"] = ("n1", ())
        retry = _updatable(installer)
        with patch("updatable.installer_updatable.build_storage_provider", return_value=_storage_serving(published)):
            failed = retry()

        assert compare("eq", failed, [])
        assert compare("eq", retry.added, ["newdep"])

    def test_products_no_longer_required_are_removed(self, tmp_path: Path, installer: Path) -> None:
        """Dropped parents and the parents only they required are removed; git copies are moved."""
        site = installer / "site"
        site.mkdir()
        (site / "description.xml").write_text(
            '<product name="site" version="2026.01"><parents><parent name="acme"/></parents></product>',
            encoding="utf-8",
        )
        _write_storage_product(installer / "acme", "old", ("kbot", "old", "oldgit"))
        _write_storage_product(installer / "kbot", "k1")
        _write_storage_product(installer / "old", "o1", ("oldgrand",))
        _write_storage_product(installer / "oldgrand", "og1")
        _make_upstream(
            tmp_path / "up", "release-2026.01-dev", '<product name="oldgit" version="2026.01" type="solution"/>'
        )
        _clone(tmp_path / "up", installer / "oldgit", "release-2026.01-dev")
        provider = _storage_serving({
            "acme": ("new", ("kbot",)),
            "kbot": ("k1", ()),
            "old": ("o1", ("oldgrand",)),
            "oldgrand": ("og1", ()),
        })
        updatable = _updatable(installer)

        with patch("updatable.installer_updatable.build_storage_provider", return_value=provider):
            failed = updatable()

        assert compare("eq", failed, [])
        assert compare("eq", updatable.removed, ["old", "oldgit", "oldgrand"])
        assert compare("eq", _folders(installer), ["acme", "kbot", "site"])
        assert updatable.moved_dir is not None
        assert compare("eq", updatable.moved_dir.name.startswith(".removed_"), True)
        assert compare("eq", (updatable.moved_dir / "oldgit" / ".git").is_dir(), True)

    def test_bundle_keeps_a_dropped_parent_it_still_lists(self, installer: Path) -> None:
        """A bundle update removes a dropped parent unless the new bundle lists it, and downloads nothing else."""
        bundle = {"name": "ev-basic", "version": "2025.03.0016", "versions": []}
        (installer / "bundle.json").write_text(json.dumps(bundle), encoding="utf-8")
        _write_storage_product(installer / "acme", "old", ("listed", "gone"))
        _write_storage_product(installer / "listed", "l1")
        _write_storage_product(installer / "gone", "g1")

        def _download(_path: Path) -> None:
            _write_storage_product(installer / "acme", "new")
            new_bundle = {
                "name": "ev-basic",
                "version": "2025.03.0017",
                "versions": [{"name": "acme"}, {"name": "listed"}],
            }
            (installer / "bundle.json").write_text(json.dumps(new_bundle), encoding="utf-8")

        updatable = _updatable(installer)
        with (
            patch("updatable.installer_updatable.build_configured_storage"),
            patch("updatable.installer_updatable.find_latest_bundle_name", return_value="ev-basic-2025.03.0017"),
            patch("updatable.installer_updatable.BundleDownloadable") as bundle_downloadable,
            patch("updatable.installer_updatable.build_storage_provider") as build_provider,
        ):
            bundle_downloadable.return_value.download.side_effect = _download
            failed = updatable()

        assert compare("eq", failed, [])
        assert compare("eq", updatable.removed, ["gone"])
        assert compare("eq", _folders(installer), ["acme", "bundle.json", "listed"])
        build_provider.assert_not_called()
