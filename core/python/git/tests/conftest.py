"""Shared fixtures for the git package unit tests."""

from pathlib import Path
from unittest.mock import create_autospec

import pytest
from pytest_mock import MockerFixture

from git.models import GitRepo
from git.versioner import VersionerBase
from utils.version import Version

# --- auth_factory ---

@pytest.fixture
def mock_add_ssh_auth(mocker: MockerFixture):
    """Provide a strict mock of the SSH auth builder used by the factory.

    Replaces: git.auth_factory.add_ssh_auth.
    Kind: mock.
    Behaviour: returns a sentinel object and records the call.
    Not exercised: real SshAuth construction and key discovery.
    Scope: function (cheap, per-test call recording).
    """
    mock = mocker.patch("git.auth_factory.add_ssh_auth", autospec=True)
    mock.return_value = mocker.sentinel.ssh_auth
    return mock


@pytest.fixture
def mock_add_http_auth(mocker: MockerFixture):
    """Provide a strict mock of the HTTP auth builder used by the factory.

    Replaces: git.auth_factory.add_http_auth.
    Kind: mock.
    Behaviour: returns a sentinel object and records the call.
    Not exercised: real BasicAuth construction.
    Scope: function (cheap, per-test call recording).
    """
    mock = mocker.patch("git.auth_factory.add_http_auth", autospec=True)
    mock.return_value = mocker.sentinel.http_auth
    return mock



# --- models / io / bootstrap ---


@pytest.fixture
def mock_repo() -> GitRepo:
    """Provide a strict mock of a GitRepo exporting one file.

    Replaces: git.models.GitRepo (instance, spec_set).
    Kind: mock.
    Behaviour: ``export()`` returns ``{"conf/a.txt": "content"}``.
    Not exercised: real product/settings serialization.
    Scope: function (mutable call records).
    """
    repo = create_autospec(GitRepo, spec_set=True, instance=True)
    repo.export.return_value = {"conf/a.txt": "content"}
    return repo

# --- io ---


@pytest.fixture
def stub_ensure_file_path(mocker: MockerFixture):
    """Provide a stub of ensure_file_path that creates parent directories.

    Replaces: git.io.ensure_file_path.
    Kind: stub.
    Behaviour: creates the parent directory of the path and returns the path.
    Not exercised: the real path validation of ``utils.path_utils``.
    Scope: function (records calls per test).
    """

    def _ensure(path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    return mocker.patch("git.io.ensure_file_path", autospec=True, side_effect=_ensure)


# --- bootstrap ---


@pytest.fixture
def mock_versioner() -> VersionerBase:
    """Provide a strict mock of a versioner.

    Replaces: git.versioner.VersionerBase (instance, spec_set).
    Kind: mock.
    Behaviour: every operation returns a default mock value.
    Not exercised: real git operations.
    Scope: function (mutable call records).
    """
    return create_autospec(VersionerBase, spec_set=True, instance=True)


@pytest.fixture
def stub_versions() -> list[Version]:
    """Provide two versions whose dev branches are release-1-dev and release-2-dev.

    Replaces: utils.version.Version (instances, spec_set).
    Kind: stub.
    Behaviour: ``to_branch(with_env=True)`` returns the branch name.
    Not exercised: real branch name computation.
    Scope: function (mutable call records).
    """
    versions = []
    for branch in ("release-1-dev", "release-2-dev"):
        version = create_autospec(Version, spec_set=True, instance=True)
        version.to_branch.return_value = branch
        versions.append(version)
    return versions


@pytest.fixture
def mock_write_repository(mocker: MockerFixture):
    """Provide a strict mock of write_repository used by the bootstrap.

    Replaces: git.bootstrap.write_repository.
    Kind: mock.
    Behaviour: does nothing.
    Not exercised: writing files to disk.
    Scope: function (mutable call records).
    """
    return mocker.patch("git.bootstrap.write_repository", autospec=True)
