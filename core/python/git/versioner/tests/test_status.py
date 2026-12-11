"""Tests for versioner.status module."""

import pytest

from git.versioner.status import RepoStatus
from utils.utils_for_unit_tests import compare


def test_staged_valid_concatenates_all_kinds() -> None:
    status = RepoStatus(staged_added=["a"], staged_deleted=["d"], staged_modified=["m"])
    assert compare("eq", status.staged, ["a", "d", "m"])


@pytest.mark.parametrize(
    "params, expected",
    [({}, False), ({"unstaged": ["u"]}, False), ({"staged_added": ["a"]}, True)],
)
def test_hasstagedchanges_valid_reflects_index(params: dict, expected: bool) -> None:
    assert compare("eq", RepoStatus(**params).has_staged_changes, expected)


@pytest.mark.parametrize(
    "params, expected",
    [
        ({}, True),
        ({"staged_modified": ["m"]}, False),
        ({"unstaged": ["u"]}, False),
        ({"untracked": ["t"]}, False),
    ],
)
def test_isclean_valid_reflects_all_changes(params: dict, expected: bool) -> None:
    assert compare("eq", RepoStatus(**params).is_clean, expected)


def test_changed_valid_excludes_untracked_and_sorts() -> None:
    status = RepoStatus(staged_added=["b"], unstaged=["a", "b"], untracked=["z"])
    assert compare("eq", status.changed, ["a", "b"])
