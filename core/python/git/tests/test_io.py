"""Tests for git.io module."""

from pathlib import Path

from git.io import write_repository
from git.models import GitRepo
from utils.utils_for_unit_tests import compare


def test_writerepository_valid_writes_exported_content(
    mock_repo: GitRepo, stub_ensure_file_path, tmp_path: Path
) -> None:
    write_repository(mock_repo, tmp_path)

    assert compare("eq", (tmp_path / "conf" / "a.txt").read_text(encoding="utf-8"), "content")


def test_writerepository_valid_resolves_root_before_ensuring_path(
    mock_repo: GitRepo, stub_ensure_file_path, tmp_path: Path
) -> None:
    write_repository(mock_repo, str(tmp_path))

    stub_ensure_file_path.assert_called_once_with(tmp_path.resolve() / "conf/a.txt")


def test_writerepository_valid_empty_export_writes_nothing(
    mock_repo: GitRepo, stub_ensure_file_path
) -> None:
    mock_repo.export.return_value = {}

    write_repository(mock_repo, "unused")

    stub_ensure_file_path.assert_not_called()
