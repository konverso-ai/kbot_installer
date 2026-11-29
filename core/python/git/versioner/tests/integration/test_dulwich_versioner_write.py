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


def _commit_all(repo: Repo, message: bytes = b"msg") -> bytes:
    """Stage everything and commit."""
    porcelain.add(repo, paths=".")
    return porcelain.commit(repo, message=message, author=AUTHOR, committer=AUTHOR)


#
# add
#


def test_add_valid_stages_named_files(
    versioner: DulwichVersioner, write_repo_path: Path
) -> None:
    (write_repo_path / "new.txt").write_text("new")
    versioner.add(write_repo_path, ["new.txt"])
    assert compare("eq", versioner.status(write_repo_path).staged_added, ["new.txt"])


@pytest.mark.parametrize(
    "attribute, expected", [("staged_deleted", ["a.txt"]), ("staged_added", ["new.txt"])]
)
def test_add_valid_without_files_stages_deletions(
    versioner: DulwichVersioner, write_repo_path: Path, attribute: str, expected: list[str]
) -> None:
    """add(None) must behave like 'git add --all' and stage deletions."""
    (write_repo_path / "a.txt").unlink()
    (write_repo_path / "new.txt").write_text("new")
    versioner.add(write_repo_path)
    assert compare("eq", getattr(versioner.status(write_repo_path), attribute), expected)


#
# remove
#


def test_remove_valid_deletes_file_from_working_tree(
    versioner: DulwichVersioner, write_repo_path: Path
) -> None:
    versioner.remove(write_repo_path, ["sub/b.txt"])
    assert compare("eq", (write_repo_path / "sub" / "b.txt").exists(), False)


def test_remove_valid_stages_deletion(versioner: DulwichVersioner, write_repo_path: Path) -> None:
    versioner.remove(write_repo_path, ["sub/b.txt"])
    assert compare("eq", versioner.status(write_repo_path).staged_deleted, ["sub/b.txt"])


def test_remove_valid_empty_list_is_noop(
    versioner: DulwichVersioner, write_repo_path: Path
) -> None:
    versioner.remove(write_repo_path, [])
    assert compare("eq", versioner.status(write_repo_path).is_clean, True)


def test_remove_invalid_unknown_path_raises(
    versioner: DulwichVersioner, write_repo_path: Path
) -> None:
    with pytest.raises(VersionerError, match="Failed to remove files"):
        versioner.remove(write_repo_path, ["does-not-exist.txt"])


#
# unstage
#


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
    versioner: DulwichVersioner, write_repo_path: Path
) -> None:
    versioner.unstage(write_repo_path, [])
    assert compare("eq", versioner.status(write_repo_path).is_clean, True)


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
    versioner: DulwichVersioner, write_repo_path: Path
) -> None:
    with pytest.raises(VersionerError, match="Failed to unstage files"):
        versioner.unstage(write_repo_path, ["does-not-exist.txt"])


def test_unstage_invalid_absolute_path_out_of_the_repository_raises(
    versioner: DulwichVersioner, write_repo_path: Path, tmp_path: Path
) -> None:
    with pytest.raises(VersionerError, match="Failed to unstage files"):
        versioner.unstage(write_repo_path, [str(tmp_path / "outside.txt")])


#
# restore_files
#


def test_restore_files_valid_discards_working_tree_changes(
    versioner: DulwichVersioner, write_repo_path: Path
) -> None:
    (write_repo_path / "a.txt").write_text("modified")
    versioner.restore_files(write_repo_path, ["a.txt"])
    assert compare("eq", (write_repo_path / "a.txt").read_text(), "a1")


def test_restore_files_valid_leaves_the_repository_clean(
    versioner: DulwichVersioner, write_repo_path: Path
) -> None:
    (write_repo_path / "a.txt").write_text("modified")
    versioner.restore_files(write_repo_path, ["a.txt"])
    assert compare("eq", versioner.status(write_repo_path).is_clean, True)


def test_restore_files_valid_leaves_other_files_untouched(
    versioner: DulwichVersioner, write_repo_path: Path
) -> None:
    (write_repo_path / "a.txt").write_text("modified-a")
    (write_repo_path / "sub" / "b.txt").write_text("modified-b")
    versioner.restore_files(write_repo_path, ["a.txt"])
    assert compare("eq", (write_repo_path / "sub" / "b.txt").read_text(), "modified-b")


#
# reset_hard
#


def test_reset_hard_valid_discards_changes_in_the_working_tree(reset_to_head: Path) -> None:
    assert compare("eq", (reset_to_head / "a.txt").read_text(), "a1")


def test_reset_hard_valid_leaves_the_repository_clean(
    versioner: DulwichVersioner, reset_to_head: Path
) -> None:
    assert compare("eq", versioner.status(reset_to_head).is_clean, True)


def test_reset_hard_valid_rewinds_head_to_tag(
    versioner: DulwichVersioner, rewound_to_tag: tuple[Path, str]
) -> None:
    path, original = rewound_to_tag
    assert compare("eq", versioner.head_commit_id(path), original)


def test_reset_hard_valid_rewinds_working_tree_to_tag(rewound_to_tag: tuple[Path, str]) -> None:
    assert compare("eq", (rewound_to_tag[0] / "a.txt").read_text(), "a1")


def test_reset_hard_invalid_unknown_revision_raises(
    versioner: DulwichVersioner, write_repo_path: Path
) -> None:
    with pytest.raises(VersionerError):
        versioner.reset_hard(write_repo_path, "no-such-tag")


#
# tags
#


def test_create_tag_valid_lightweight_tag_is_listed(
    versioner: DulwichVersioner, write_repo_path: Path
) -> None:
    versioner.create_tag(write_repo_path, "v1.0.0")
    assert compare("eq", versioner.list_tags(write_repo_path), ["v1.0.0"])


def test_create_tag_valid_annotated_tag_is_listed(
    versioner: DulwichVersioner, write_repo_path: Path
) -> None:
    versioner.create_tag(write_repo_path, "v2.0.0", message="release")
    assert compare("eq", versioner.list_tags(write_repo_path), ["v2.0.0"])


def test_create_tag_invalid_duplicate_raises(
    versioner: DulwichVersioner, write_repo_path: Path
) -> None:
    versioner.create_tag(write_repo_path, "dup")
    with pytest.raises(VersionerError, match="already exists"):
        versioner.create_tag(write_repo_path, "dup")


def test_list_tags_valid_returns_sorted_names(
    versioner: DulwichVersioner, write_repo_path: Path
) -> None:
    versioner.create_tag(write_repo_path, "zeta")
    versioner.create_tag(write_repo_path, "alpha")
    versioner.create_tag(write_repo_path, "middle")
    assert compare("eq", versioner.list_tags(write_repo_path), ["alpha", "middle", "zeta"])


#
# commit
#


def test_commit_valid_returns_commit_id(versioner: DulwichVersioner, write_repo_path: Path) -> None:
    (write_repo_path / "a.txt").write_text("a2")
    versioner.add(write_repo_path, ["a.txt"])
    commit_id = versioner.commit(write_repo_path, "update a")
    assert compare("eq", versioner.head_commit_id(write_repo_path), commit_id)


def test_commit_valid_without_staged_changes_returns_none(
    versioner: DulwichVersioner, write_repo_path: Path
) -> None:
    assert compare("eq", versioner.commit(write_repo_path, "nothing"), None)


def test_commit_valid_with_only_unstaged_and_untracked_changes_returns_none(
    versioner: DulwichVersioner, write_repo_path: Path
) -> None:
    (write_repo_path / "a.txt").write_text("a2")
    (write_repo_path / "untracked.txt").write_text("u")
    assert compare("eq", versioner.commit(write_repo_path, "nothing staged"), None)


@pytest.mark.parametrize("field", ["author", "committer"])
def test_commit_valid_uses_per_call_author(
    versioner: DulwichVersioner, write_repo_path: Path, field: str
) -> None:
    (write_repo_path / "a.txt").write_text("a2")
    versioner.add(write_repo_path, ["a.txt"])
    commit_id = versioner.commit(write_repo_path, "by alice", author=Author(name="Alice", email="alice@example.com"))
    with Repo(str(write_repo_path)) as repo:
        value = getattr(repo[commit_id.encode()], field)
    assert compare("eq", value, b"Alice <alice@example.com>")


def test_commit_valid_falls_back_to_versioner_author(write_repo_path: Path) -> None:
    author = Author(name="Default", email="default@example.com")
    versioner = DulwichVersioner(author=author)
    (write_repo_path / "a.txt").write_text("a2")
    versioner.add(write_repo_path, ["a.txt"])

    commit_id = versioner.commit(write_repo_path, "by default")

    with Repo(str(write_repo_path)) as repo:
        commit = repo[commit_id.encode()]
    assert compare("eq", commit.author, b"Default <default@example.com>")


def test_commit_valid_records_deletions_staged_by_remove(
    versioner: DulwichVersioner, committed_removal: Path
) -> None:
    assert compare("eq", versioner.status(committed_removal).is_clean, True)


def test_commit_valid_deletion_removes_file_from_working_tree(committed_removal: Path) -> None:
    assert compare("eq", (committed_removal / "a.txt").exists(), False)


def test_commit_valid_ignores_failing_client_hooks(
    versioner: DulwichVersioner, write_repo_path: Path
) -> None:
    hooks_dir = write_repo_path / ".git" / "hooks"
    hooks_dir.mkdir(exist_ok=True)
    (hooks_dir / "pre-commit").write_text("#!/bin/sh\nexit 1\n")
    (hooks_dir / "commit-msg").write_text("#!/bin/sh\nexit 1\n")
    (hooks_dir / "pre-commit").chmod(0o755)
    (hooks_dir / "commit-msg").chmod(0o755)
    (write_repo_path / "a.txt").write_text("a2")
    versioner.add(write_repo_path, ["a.txt"])

    commit_id = versioner.commit(write_repo_path, "")

    assert compare("eq", versioner.head_commit_id(write_repo_path), commit_id)
