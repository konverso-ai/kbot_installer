"""Tests for git.bootstrap module."""

from pathlib import Path
from unittest.mock import call

from git.bootstrap import bootstrap_repository

_BRANCHES = ["release-1-dev", "release-2-dev"]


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
