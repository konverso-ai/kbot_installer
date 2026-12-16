"""Tests for the versioner package exports."""

import pytest

import git.versioner as versioner
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    "name",
    [
        "Author",
        "BranchNotFoundError",
        "DetachedHeadError",
        "MergeConflictError",
        "NoSuchRepositoryPathError",
        "NotAGitRepositoryError",
        "PullResult",
        "RemoteNotFoundError",
        "RepoStatus",
        "RepositoryNotFoundError",
        "VersionerBase",
        "VersionerError",
        "add_versioner",
    ],
)
def test_package_valid_exports_name(name: str) -> None:
    assert compare("in", name, versioner.__all__)


def test_package_valid_all_names_resolve() -> None:
    assert compare("eq", [n for n in versioner.__all__ if not hasattr(versioner, n)], [])
