"""Tests for the write API of the Dulwich versioner.

These tests build real repositories on disk rather than mocking Dulwich, so
they validate the actual behaviour the kbot code base relies on.
"""

from pathlib import Path

import pytest
from dulwich import porcelain
from dulwich.repo import Repo

from git.versioner.author import Author
from git.versioner.dulwich_versioner import DulwichVersioner
from git.versioner.errors import VersionerError
from utils.utils_for_unit_tests import compare

AUTHOR = b"Tester <tester@example.com>"


@pytest.fixture
def versioner() -> DulwichVersioner:
    """Create a DulwichVersioner without authentication."""
    return DulwichVersioner()


def _commit_all(repo: Repo, message: bytes = b"msg") -> bytes:
    """Stage everything and commit."""
    porcelain.add(repo, paths=".")
    return porcelain.commit(repo, message=message, author=AUTHOR, committer=AUTHOR)


@pytest.fixture
def repo_path(tmp_path: Path) -> Path:
    """Create a repository with two committed files."""
    path = tmp_path / "repo"
    path.mkdir()
    (path / "sub").mkdir()
    (path / "a.txt").write_text("a1")
    (path / "sub" / "b.txt").write_text("b1")
    with porcelain.init(str(path)) as repo:
        _commit_all(repo)
    return path


#
# add
#


def test_add_valid_stages_named_files(
    versioner: DulwichVersioner, repo_path: Path
) -> None:
    (repo_path / "new.txt").write_text("new")
    versioner.add(repo_path, ["new.txt"])
    assert compare("eq", versioner.status(repo_path).staged_added, ["new.txt"])


@pytest.mark.parametrize(
    "attribute, expected", [("staged_deleted", ["a.txt"]), ("staged_added", ["new.txt"])]
)
def test_add_valid_without_files_stages_deletions(
    versioner: DulwichVersioner, repo_path: Path, attribute: str, expected: list[str]
) -> None:
    """add(None) must behave like 'git add --all' and stage deletions."""
    (repo_path / "a.txt").unlink()
    (repo_path / "new.txt").write_text("new")
    versioner.add(repo_path)
    assert compare("eq", getattr(versioner.status(repo_path), attribute), expected)


#
# remove
#


def test_remove_valid_deletes_file_from_working_tree(
    versioner: DulwichVersioner, repo_path: Path
) -> None:
    versioner.remove(repo_path, ["sub/b.txt"])
    assert compare("eq", (repo_path / "sub" / "b.txt").exists(), False)


def test_remove_valid_stages_deletion(versioner: DulwichVersioner, repo_path: Path) -> None:
    versioner.remove(repo_path, ["sub/b.txt"])
    assert compare("eq", versioner.status(repo_path).staged_deleted, ["sub/b.txt"])


def test_remove_valid_empty_list_is_noop(
    versioner: DulwichVersioner, repo_path: Path
) -> None:
    versioner.remove(repo_path, [])
    assert compare("eq", versioner.status(repo_path).is_clean, True)


def test_remove_invalid_unknown_path_raises(
    versioner: DulwichVersioner, repo_path: Path
) -> None:
    with pytest.raises(VersionerError, match="Failed to remove files"):
        versioner.remove(repo_path, ["does-not-exist.txt"])


#
# unstage
#


@pytest.fixture
def unstaged_edit(versioner: DulwichVersioner, repo_path: Path) -> Path:
    """Stage a modification of a.txt, unstage it and return the repository path."""
    (repo_path / "a.txt").write_text("a2")
    versioner.add(repo_path, ["a.txt"])
    versioner.unstage(repo_path, ["a.txt"])
    return repo_path


@pytest.mark.parametrize(
    "attribute, expected", [("staged", []), ("unstaged", ["a.txt"])]
)
def test_unstage_valid_leaves_the_edit_unstaged(
    versioner: DulwichVersioner, unstaged_edit: Path, attribute: str, expected: list[str]
) -> None:
    assert compare("eq", getattr(versioner.status(unstaged_edit), attribute), expected)


def test_unstage_valid_keeps_working_tree_changes(unstaged_edit: Path) -> None:
    assert compare("eq", (unstaged_edit / "a.txt").read_text(), "a2")


def test_unstage_valid_empty_list_is_noop(
    versioner: DulwichVersioner, repo_path: Path
) -> None:
    versioner.unstage(repo_path, [])
    assert compare("eq", versioner.status(repo_path).is_clean, True)


@pytest.fixture(params=[False, True], ids=["relative", "absolute"])
def unstaged_pair(request: pytest.FixtureRequest, versioner: DulwichVersioner, repo_path: Path) -> Path:
    """Stage a modification and an addition, then unstage both by relative or absolute path."""
    (repo_path / "a.txt").write_text("a2")
    (repo_path / "new.txt").write_text("new")
    versioner.add(repo_path, ["a.txt", "new.txt"])
    names = ["a.txt", "new.txt"]
    versioner.unstage(repo_path, [str(repo_path / name) for name in names] if request.param else names)
    return repo_path


@pytest.mark.parametrize(
    "attribute, expected",
    [("staged", []), ("unstaged", ["a.txt"]), ("untracked", ["new.txt"])],
)
def test_unstage_valid_staged_addition_becomes_untracked(
    versioner: DulwichVersioner, unstaged_pair: Path, attribute: str, expected: list[str]
) -> None:
    assert compare("eq", getattr(versioner.status(unstaged_pair), attribute), expected)


def test_unstage_valid_staged_addition_keeps_its_content(unstaged_pair: Path) -> None:
    assert compare("eq", (unstaged_pair / "new.txt").read_text(), "new")


@pytest.mark.parametrize("attribute, expected", [("staged", []), ("untracked", ["new.txt"])])
def test_unstage_valid_addition_without_any_commit(
    versioner: DulwichVersioner, tmp_path: Path, attribute: str, expected: list[str]
) -> None:
    porcelain.init(str(tmp_path)).close()
    (tmp_path / "new.txt").write_text("new")
    versioner.add(tmp_path, ["new.txt"])
    versioner.unstage(tmp_path, ["new.txt"])
    assert compare("eq", getattr(versioner.status(tmp_path), attribute), expected)


def test_unstage_invalid_unknown_path_raises(
    versioner: DulwichVersioner, repo_path: Path
) -> None:
    with pytest.raises(VersionerError, match="Failed to unstage files"):
        versioner.unstage(repo_path, ["does-not-exist.txt"])


def test_unstage_invalid_absolute_path_out_of_the_repository_raises(
    versioner: DulwichVersioner, repo_path: Path, tmp_path: Path
) -> None:
    with pytest.raises(VersionerError, match="Failed to unstage files"):
        versioner.unstage(repo_path, [str(tmp_path / "outside.txt")])


#
# restore_files
#


def test_restore_files_valid_discards_working_tree_changes(
    versioner: DulwichVersioner, repo_path: Path
) -> None:
    (repo_path / "a.txt").write_text("modified")
    versioner.restore_files(repo_path, ["a.txt"])
    assert compare("eq", (repo_path / "a.txt").read_text(), "a1")


def test_restore_files_valid_leaves_the_repository_clean(
    versioner: DulwichVersioner, repo_path: Path
) -> None:
    (repo_path / "a.txt").write_text("modified")
    versioner.restore_files(repo_path, ["a.txt"])
    assert compare("eq", versioner.status(repo_path).is_clean, True)


def test_restore_files_valid_leaves_other_files_untouched(
    versioner: DulwichVersioner, repo_path: Path
) -> None:
    (repo_path / "a.txt").write_text("modified-a")
    (repo_path / "sub" / "b.txt").write_text("modified-b")
    versioner.restore_files(repo_path, ["a.txt"])
    assert compare("eq", (repo_path / "sub" / "b.txt").read_text(), "modified-b")


#
# reset_hard
#


@pytest.fixture
def reset_to_head(versioner: DulwichVersioner, repo_path: Path) -> Path:
    """Modify and stage a.txt, then hard-reset to HEAD; return the repository path."""
    (repo_path / "a.txt").write_text("modified")
    versioner.add(repo_path, ["a.txt"])
    versioner.reset_hard(repo_path)
    return repo_path


def test_reset_hard_valid_discards_changes_in_the_working_tree(reset_to_head: Path) -> None:
    assert compare("eq", (reset_to_head / "a.txt").read_text(), "a1")


def test_reset_hard_valid_leaves_the_repository_clean(
    versioner: DulwichVersioner, reset_to_head: Path
) -> None:
    assert compare("eq", versioner.status(reset_to_head).is_clean, True)


@pytest.fixture
def rewound_to_tag(versioner: DulwichVersioner, repo_path: Path) -> tuple[Path, str]:
    """Commit a second change, hard-reset to the 'checkpoint' tag; return the path and tagged commit id."""
    versioner.create_tag(repo_path, "checkpoint")
    original = versioner.head_commit_id(repo_path)
    (repo_path / "a.txt").write_text("a2")
    with Repo(str(repo_path)) as repo:
        _commit_all(repo, b"second")
    versioner.reset_hard(repo_path, "checkpoint")
    return repo_path, original


def test_reset_hard_valid_rewinds_head_to_tag(
    versioner: DulwichVersioner, rewound_to_tag: tuple[Path, str]
) -> None:
    path, original = rewound_to_tag
    assert compare("eq", versioner.head_commit_id(path), original)


def test_reset_hard_valid_rewinds_working_tree_to_tag(rewound_to_tag: tuple[Path, str]) -> None:
    assert compare("eq", (rewound_to_tag[0] / "a.txt").read_text(), "a1")


def test_reset_hard_invalid_unknown_revision_raises(
    versioner: DulwichVersioner, repo_path: Path
) -> None:
    with pytest.raises(VersionerError):
        versioner.reset_hard(repo_path, "no-such-tag")


#
# tags
#


def test_create_tag_valid_lightweight_tag_is_listed(
    versioner: DulwichVersioner, repo_path: Path
) -> None:
    versioner.create_tag(repo_path, "v1.0.0")
    assert compare("eq", versioner.list_tags(repo_path), ["v1.0.0"])


def test_create_tag_valid_annotated_tag_is_listed(
    versioner: DulwichVersioner, repo_path: Path
) -> None:
    versioner.create_tag(repo_path, "v2.0.0", message="release")
    assert compare("eq", versioner.list_tags(repo_path), ["v2.0.0"])


def test_create_tag_invalid_duplicate_raises(
    versioner: DulwichVersioner, repo_path: Path
) -> None:
    versioner.create_tag(repo_path, "dup")
    with pytest.raises(VersionerError, match="already exists"):
        versioner.create_tag(repo_path, "dup")


def test_list_tags_valid_returns_sorted_names(
    versioner: DulwichVersioner, repo_path: Path
) -> None:
    versioner.create_tag(repo_path, "zeta")
    versioner.create_tag(repo_path, "alpha")
    versioner.create_tag(repo_path, "middle")
    assert compare("eq", versioner.list_tags(repo_path), ["alpha", "middle", "zeta"])


#
# commit
#


def test_commit_valid_returns_commit_id(versioner: DulwichVersioner, repo_path: Path) -> None:
    (repo_path / "a.txt").write_text("a2")
    versioner.add(repo_path, ["a.txt"])
    commit_id = versioner.commit(repo_path, "update a")
    assert compare("eq", versioner.head_commit_id(repo_path), commit_id)


def test_commit_valid_without_staged_changes_returns_none(
    versioner: DulwichVersioner, repo_path: Path
) -> None:
    assert compare("eq", versioner.commit(repo_path, "nothing"), None)


def test_commit_valid_with_only_unstaged_and_untracked_changes_returns_none(
    versioner: DulwichVersioner, repo_path: Path
) -> None:
    (repo_path / "a.txt").write_text("a2")
    (repo_path / "untracked.txt").write_text("u")
    assert compare("eq", versioner.commit(repo_path, "nothing staged"), None)


@pytest.mark.parametrize("field", ["author", "committer"])
def test_commit_valid_uses_per_call_author(
    versioner: DulwichVersioner, repo_path: Path, field: str
) -> None:
    (repo_path / "a.txt").write_text("a2")
    versioner.add(repo_path, ["a.txt"])
    commit_id = versioner.commit(repo_path, "by alice", author=Author(name="Alice", email="alice@example.com"))
    with Repo(str(repo_path)) as repo:
        value = getattr(repo[commit_id.encode()], field)
    assert compare("eq", value, b"Alice <alice@example.com>")


def test_commit_valid_falls_back_to_versioner_author(repo_path: Path) -> None:
    author = Author(name="Default", email="default@example.com")
    versioner = DulwichVersioner(author=author)
    (repo_path / "a.txt").write_text("a2")
    versioner.add(repo_path, ["a.txt"])

    commit_id = versioner.commit(repo_path, "by default")

    with Repo(str(repo_path)) as repo:
        commit = repo[commit_id.encode()]
    assert compare("eq", commit.author, b"Default <default@example.com>")


@pytest.fixture
def committed_removal(versioner: DulwichVersioner, repo_path: Path) -> Path:
    """Remove a.txt and commit the deletion; return the repository path."""
    versioner.remove(repo_path, ["a.txt"])
    versioner.commit(repo_path, "drop a")
    return repo_path


def test_commit_valid_records_deletions_staged_by_remove(
    versioner: DulwichVersioner, committed_removal: Path
) -> None:
    assert compare("eq", versioner.status(committed_removal).is_clean, True)


def test_commit_valid_deletion_removes_file_from_working_tree(committed_removal: Path) -> None:
    assert compare("eq", (committed_removal / "a.txt").exists(), False)


def test_commit_valid_ignores_failing_client_hooks(
    versioner: DulwichVersioner, repo_path: Path
) -> None:
    hooks_dir = repo_path / ".git" / "hooks"
    hooks_dir.mkdir(exist_ok=True)
    (hooks_dir / "pre-commit").write_text("#!/bin/sh\nexit 1\n")
    (hooks_dir / "commit-msg").write_text("#!/bin/sh\nexit 1\n")
    (hooks_dir / "pre-commit").chmod(0o755)
    (hooks_dir / "commit-msg").chmod(0o755)
    (repo_path / "a.txt").write_text("a2")
    versioner.add(repo_path, ["a.txt"])

    commit_id = versioner.commit(repo_path, "")

    assert compare("eq", versioner.head_commit_id(repo_path), commit_id)
