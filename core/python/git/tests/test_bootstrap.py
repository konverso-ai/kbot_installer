"""Tests for git.bootstrap module."""

from pathlib import Path
from unittest.mock import call, create_autospec

import pytest
from pytest_mock import MockerFixture

from git.bootstrap import bootstrap_repository
from git.versioner import VersionerBase
from utils.version import Version

_BRANCHES = ["release-1-dev", "release-2-dev"]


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
    for branch in _BRANCHES:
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


def test_bootstraprepository_valid_checks_out_each_branch(
    mock_repo, mock_versioner, stub_versions, mock_write_repository, tmp_path: Path
) -> None:
    bootstrap_repository(mock_repo, mock_versioner, tmp_path, stub_versions)

    mock_versioner.checkout.assert_has_calls([call(tmp_path, b) for b in _BRANCHES])


def test_bootstraprepository_valid_writes_repository_per_version(
    mock_repo, mock_versioner, stub_versions, mock_write_repository, tmp_path: Path
) -> None:
    bootstrap_repository(mock_repo, mock_versioner, tmp_path, stub_versions)

    mock_write_repository.assert_has_calls([call(mock_repo, tmp_path)] * 2)


def test_bootstraprepository_valid_adds_per_version(
    mock_repo, mock_versioner, stub_versions, mock_write_repository, tmp_path: Path
) -> None:
    bootstrap_repository(mock_repo, mock_versioner, tmp_path, stub_versions)

    mock_versioner.add.assert_has_calls([call(tmp_path)] * 2)


def test_bootstraprepository_valid_commits_with_branch_message(
    mock_repo, mock_versioner, stub_versions, mock_write_repository, tmp_path: Path
) -> None:
    bootstrap_repository(mock_repo, mock_versioner, tmp_path, stub_versions)

    mock_versioner.commit.assert_has_calls(
        [call(tmp_path, f"chore: initial commit for {b}") for b in _BRANCHES]
    )


def test_bootstraprepository_valid_pushes_all_branches_once(
    mock_repo, mock_versioner, stub_versions, mock_write_repository, tmp_path: Path
) -> None:
    bootstrap_repository(mock_repo, mock_versioner, tmp_path, stub_versions)

    mock_versioner.push_branches.assert_called_once_with(tmp_path, _BRANCHES)
