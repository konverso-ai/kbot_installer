"""Tests for versioner.pull_result module."""

import pytest

from git.versioner.pull_result import PullResult
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    "params, expected",
    [
        ({}, []),
        ({"added": ["b"], "modified": ["a", "b"], "deleted": ["c"]}, ["a", "b", "c"]),
    ],
)
def test_changed_valid_returns_sorted_unique_paths(params: dict, expected: list) -> None:
    assert compare("eq", PullResult(**params).changed, expected)


@pytest.mark.parametrize(
    "params, expected",
    [
        ({}, False),
        ({"added": ["a"]}, True),
        ({"modified": ["a"]}, True),
        ({"deleted": ["a"]}, True),
    ],
)
def test_haschanges_valid_reflects_paths(params: dict, expected: bool) -> None:
    assert compare("eq", PullResult(**params).has_changes, expected)


@pytest.mark.parametrize(
    "old, new, expected",
    [("a", "a", True), ("a", "b", False), (None, None, True), (None, "b", False)],
)
def test_isfastforwardnoop_valid_compares_commit_ids(old: str | None, new: str | None, expected: bool) -> None:
    assert compare("eq", PullResult(old_commit_id=old, new_commit_id=new).is_fast_forward_noop, expected)
