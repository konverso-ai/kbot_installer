"""Fixtures for the upgradable integration tests: real dulwich clones of local origin repositories."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from dulwich import porcelain
from dulwich.repo import Repo
from unittest.mock import patch

from storage.base import StorageBackendEnum
from upgradable.installer_upgradable import InstallerUpgradable

_AUTHOR = b"Tester <tester@example.com>"


def _xml(name: str, version: str) -> str:
    return f'<product name="{name}" version="{version}" type="solution"><parents/></product>'


def _commit_all(repo: Repo, message: bytes) -> bytes:
    porcelain.add(repo, paths=".")
    return porcelain.commit(repo, message=message, author=_AUTHOR, committer=_AUTHOR)


# --- installer_upgradable ---
@pytest.fixture
def installer(tmp_path: Path) -> Path:
    """Provide an empty installer directory.

    Replaces: nothing.
    Kind: data.
    Behaviour: returns ``tmp_path / "installer"``, created empty.
    Not exercised: nothing.
    Scope: function.
    """
    path = tmp_path / "installer"
    path.mkdir()
    return path


@pytest.fixture
def make_clone(tmp_path: Path, installer: Path) -> Callable[..., Path]:
    """Return a factory of installed git working copies cloned from a local origin.

    Replaces: nothing (real dulwich repositories under tmp_path).
    Kind: fake.
    Behaviour: ``make_clone("demo", "2025.03", base="release-2025.03-dev", extra_branches=("release-2026.01-dev",))``
        creates an origin whose HEAD is ``base`` (plus the extra branches, each with a new commit) and clones it
        into ``installer/demo`` on ``base``; the clone is returned.
    Not exercised: authentication and remote servers.
    Scope: function.
    """

    def _make(name: str, version: str, *, base: str, extra_branches: tuple[str, ...] = ()) -> Path:
        upstream = tmp_path / f"up_{name}"
        upstream.mkdir()
        (upstream / "description.xml").write_text(_xml(name, version), encoding="utf-8")
        (upstream / "README").write_text("a", encoding="utf-8")
        with porcelain.init(str(upstream)) as repo:
            repo.refs.set_symbolic_ref(b"HEAD", b"refs/heads/" + base.encode())
            _commit_all(repo, b"initial")
        for branch in extra_branches:
            with Repo(str(upstream)) as repo:
                base_ref = b"refs/heads/" + base.encode()
                old = repo.refs[base_ref]
                (upstream / "README").write_text(branch, encoding="utf-8")
                commit = _commit_all(repo, b"release")
                repo.refs[b"refs/heads/" + branch.encode()] = commit
                repo.refs[base_ref] = old
        target = installer / name
        with porcelain.clone(str(upstream), str(target), branch=base.encode()) as repo:
            repo.refs[b"refs/heads/" + base.encode()] = repo.head()
            repo.refs.set_symbolic_ref(b"HEAD", b"refs/heads/" + base.encode())
        return target

    return _make


@pytest.fixture
def make_upgrade(installer: Path) -> Callable[..., InstallerUpgradable]:
    """Return a factory of product upgrades of ``demo`` whose downloads are not performed.

    Replaces: upgradable.installer_upgradable.build_downloadable.
    Kind: mock.
    Behaviour: ``make_upgrade(**kwargs)`` returns an ``InstallerUpgradable`` whose ``apply`` runs the real git
        steps; product downloads are patched away for the duration of the test.
    Not exercised: product downloads.
    Scope: function.
    """
    patcher = patch("upgradable.installer_upgradable.build_downloadable")
    patcher.start()

    def _make(**kwargs: Any) -> InstallerUpgradable:
        return InstallerUpgradable(
            installer, StorageBackendEnum.NEXUS, **({"product": "demo", "version": "2026.01"} | kwargs)
        )

    yield _make
    patcher.stop()
