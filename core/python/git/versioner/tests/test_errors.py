"""Tests for versioner.errors module."""

import pytest

from git.versioner import errors
from git.versioner.errors import MergeConflictError, VersionerError
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    "child, parent",
    [
        (errors.VersionerError, Exception),
        (errors.RepositoryNotFoundError, errors.VersionerError),
        (errors.NoSuchRepositoryPathError, errors.RepositoryNotFoundError),
        (errors.NotAGitRepositoryError, errors.RepositoryNotFoundError),
        (errors.BranchNotFoundError, errors.VersionerError),
        (errors.RemoteNotFoundError, errors.VersionerError),
        (errors.DetachedHeadError, errors.VersionerError),
        (errors.MergeConflictError, errors.VersionerError),
    ],
)
def test_errors_valid_hierarchy(child: type, parent: type) -> None:
    assert compare("eq", issubclass(child, parent), True)


def test_versionererror_invalid_raised_with_message() -> None:
    with pytest.raises(VersionerError, match="boom"):
        raise VersionerError("boom")


@pytest.mark.parametrize(
    "conflicts, expected",
    [
        (None, []),
        (["a.txt", "b.txt"], ["a.txt", "b.txt"]),
    ],
)
def test_mergeconflicterror_valid_records_conflicts(conflicts: list | None, expected: list) -> None:
    assert compare("eq", MergeConflictError("msg", conflicts).conflicts, expected)


def test_mergeconflicterror_invalid_raised_with_message() -> None:
    with pytest.raises(MergeConflictError, match="conflict"):
        raise MergeConflictError("conflict", ["a"])
