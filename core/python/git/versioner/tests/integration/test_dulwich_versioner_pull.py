"""Tests for the structured pull result of the Dulwich versioner.

These tests wire two real repositories together through a local ``origin``
remote so that ``pull()`` exercises the actual fetch/merge path.
"""

from pathlib import Path

import pytest
from dulwich import porcelain
from dulwich.repo import Repo

from git.versioner.dulwich_versioner import DulwichVersioner
from git.versioner.pull_result import PullResult
from utils.utils_for_unit_tests import compare

AUTHOR = b"Tester <tester@example.com>"


@pytest.fixture
def versioner() -> DulwichVersioner:
    """Create a DulwichVersioner without authentication."""
    return DulwichVersioner()


def _commit_all(repo: Repo, message: bytes) -> bytes:
    """Stage everything and commit."""
    porcelain.add(repo, paths=".")
    return porcelain.commit(repo, message=message, author=AUTHOR, committer=AUTHOR)


@pytest.fixture
def upstream(tmp_path: Path) -> Path:
    """Create the upstream repository with an initial commit on master."""
    path = tmp_path / "upstream"
    path.mkdir()
    (path / "conf").mkdir()
    (path / "a.txt").write_text("a1")
    (path / "gone.txt").write_text("gone")
    (path / "conf" / "app.conf").write_text("c1")
    with porcelain.init(str(path)) as repo:
        _commit_all(repo, b"initial")
        repo.refs[b"refs/heads/master"] = repo.head()
    return path


@pytest.fixture
def clone(tmp_path: Path, upstream: Path) -> Path:
    """Clone the upstream repository locally."""
    path = tmp_path / "clone"
    with porcelain.clone(str(upstream), str(path), branch=b"master") as repo:
        repo.refs[b"refs/heads/master"] = repo.head()
        repo.refs.set_symbolic_ref(b"HEAD", b"refs/heads/master")
    return path


def _push_upstream_changes(upstream: Path) -> None:
    """Add, modify and delete files upstream, then commit on master."""
    (upstream / "a.txt").write_text("a2")
    (upstream / "gone.txt").unlink()
    (upstream / "new.txt").write_text("new")
    (upstream / "db").mkdir()
    (upstream / "db" / "upgrade_1_to_2.sql").write_text("sql")
    with Repo(str(upstream)) as repo:
        _commit_all(repo, b"upstream changes")
        repo.refs[b"refs/heads/master"] = repo.head()


@pytest.fixture
def pulled(versioner: DulwichVersioner, upstream: Path, clone: Path) -> PullResult:
    """Pull the upstream changes into the clone and return the result."""
    _push_upstream_changes(upstream)
    return versioner.pull(clone, "master")


def test_pull_valid_reports_added_files(pulled: PullResult) -> None:
    assert compare("eq", pulled.added, ["db/upgrade_1_to_2.sql", "new.txt"])


def test_pull_valid_reports_modified_files(pulled: PullResult) -> None:
    assert compare("eq", pulled.modified, ["a.txt"])


def test_pull_valid_reports_deleted_files(pulled: PullResult) -> None:
    assert compare("eq", pulled.deleted, ["gone.txt"])


def test_pull_valid_reports_has_changes(pulled: PullResult) -> None:
    assert compare("eq", pulled.has_changes, True)


def test_pull_valid_reports_not_a_noop(pulled: PullResult) -> None:
    assert compare("eq", pulled.is_fast_forward_noop, False)


def test_pull_valid_reports_all_changed_paths(pulled: PullResult) -> None:
    assert compare("eq", pulled.changed, ["a.txt", "db/upgrade_1_to_2.sql", "gone.txt", "new.txt"])


def test_pull_valid_reports_the_new_commit_as_head(
    versioner: DulwichVersioner, clone: Path, pulled: PullResult
) -> None:
    assert compare("eq", pulled.new_commit_id, versioner.head_commit_id(clone))


def test_pull_valid_reports_the_previous_head_as_old_commit(
    versioner: DulwichVersioner, upstream: Path, clone: Path
) -> None:
    before = versioner.head_commit_id(clone)
    _push_upstream_changes(upstream)
    assert compare("eq", versioner.pull(clone, "master").old_commit_id, before)


@pytest.mark.parametrize(
    "attribute, expected",
    [("has_changes", False), ("is_fast_forward_noop", True), ("changed", [])],
)
def test_pull_valid_without_remote_changes_reports_nothing(
    versioner: DulwichVersioner, clone: Path, attribute: str, expected: object
) -> None:
    assert compare("eq", getattr(versioner.pull(clone, "master"), attribute), expected)


@pytest.mark.parametrize(
    "name, expected",
    [("a.txt", "a2"), ("new.txt", "new"), ("gone.txt", None)],
)
def test_pull_valid_applies_changes_to_the_working_tree(
    pulled: PullResult, clone: Path, name: str, expected: str | None
) -> None:
    path = clone / name
    assert compare("eq", path.read_text() if path.exists() else None, expected)


def test_safe_pull_valid_returns_the_pull_result(
    versioner: DulwichVersioner, upstream: Path, clone: Path
) -> None:
    _push_upstream_changes(upstream)
    assert compare("eq", versioner.safe_pull(clone, "master").added, ["db/upgrade_1_to_2.sql", "new.txt"])
