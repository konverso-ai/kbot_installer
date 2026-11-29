"""Tests for git.io module."""

from pathlib import Path

import pytest
from pytest_mock import MockerFixture

from git.io import write_repository
from git.models import GitRepo
from utils.utils_for_unit_tests import compare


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
