"""Integration tests for the read-only inspection API of the Dulwich versioner.

These tests build real repositories on disk rather than mocking Dulwich, so
they validate the actual behaviour the kbot code base relies on.
"""

import os
from pathlib import Path
from unittest.mock import patch

import pytest
from dulwich import porcelain
from dulwich.index import index_entry_from_stat
from dulwich.objects import Blob
from dulwich.repo import Repo

from git.versioner.dulwich_versioner import DulwichVersioner
from git.versioner.errors import (
    BranchNotFoundError,
    NoSuchRepositoryPathError,
    NotAGitRepositoryError,
    VersionerError,
)
from utils.utils_for_unit_tests import compare

AUTHOR = b"Tester <tester@example.com>"
READ_METHODS = [
    "head_commit_id",
    "current_branch",
    "remote_url",
    "status",
    "is_bare",
    "working_dir",
    "ahead_behind",
    "list_local_branches",
]


def _commit_file(repo: Repo, name: str, content: str = "content") -> bytes:
    """Write, stage and commit a file, returning the new commit id."""
    path = Path(repo.path) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    porcelain.add(repo, paths=[str(path)])
    return porcelain.commit(repo, message=b"msg", author=AUTHOR, committer=AUTHOR)


def _write_files(root: Path, names: dict[str, str] | list[str]) -> None:
    """Create files under ``root``; a list writes each name as its own content."""
    contents = names if isinstance(names, dict) else {name: name for name in names}
    for name, content in contents.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(content)


def test_head_commit_id_valid_returns_hex_sha(versioner: DulwichVersioner, read_repo_path: Path) -> None:
    with Repo(str(read_repo_path)) as repo:
        expected = repo.head().decode()
    assert compare("eq", versioner.head_commit_id(read_repo_path), expected)


def test_head_commit_id_invalid_empty_repository_raises(versioner: DulwichVersioner, tmp_path: Path) -> None:
    porcelain.init(str(tmp_path)).close()
    with pytest.raises(VersionerError, match="no HEAD commit"):
        versioner.head_commit_id(tmp_path)


def test_current_branch_valid_returns_checked_out_branch(versioner: DulwichVersioner, read_repo_path: Path) -> None:
    with Repo(str(read_repo_path)) as repo:
        porcelain.branch_create(repo, "feature/x")
        porcelain.checkout(repo, target="feature/x")
    assert compare("eq", versioner.current_branch(read_repo_path), "feature/x")


def test_remote_url_valid_returns_configured_url(versioner: DulwichVersioner, read_repo_path: Path) -> None:
    with Repo(str(read_repo_path)) as repo:
        config = repo.get_config()
        config.set((b"remote", b"origin"), b"url", b"git@github.com:konverso-ai/kbot.git")
        config.write_to_path()
    assert compare("eq", versioner.remote_url(read_repo_path), "git@github.com:konverso-ai/kbot.git")


@pytest.mark.parametrize(
    "attribute, expected",
    [
        ("staged_added", ["staged.txt"]),
        ("unstaged", ["tracked.txt"]),
        ("untracked", ["untracked.txt"]),
        ("is_clean", False),
        ("has_staged_changes", True),
        ("changed", ["staged.txt", "tracked.txt"]),
    ],
)
def test_status_valid_reports_staged_unstaged_and_untracked(
    versioner: DulwichVersioner, read_repo_path: Path, attribute: str, expected: object
) -> None:
    (read_repo_path / "tracked.txt").write_text("modified")
    (read_repo_path / "untracked.txt").write_text("new")
    staged = read_repo_path / "staged.txt"
    staged.write_text("staged")
    with Repo(str(read_repo_path)) as repo:
        porcelain.add(repo, paths=[str(staged)])
    assert compare("eq", getattr(versioner.status(read_repo_path), attribute), expected)


@pytest.mark.parametrize("attribute, expected", [("is_clean", True), ("changed", [])])
def test_status_valid_clean_repository_is_clean(
    versioner: DulwichVersioner, read_repo_path: Path, attribute: str, expected: object
) -> None:
    assert compare("eq", getattr(versioner.status(read_repo_path), attribute), expected)


def test_status_valid_reports_untracked_like_git(versioner: DulwichVersioner, read_repo_path: Path) -> None:
    (read_repo_path / ".gitignore").write_text("*.log\nbuild/\n")
    with Repo(str(read_repo_path)) as repo:
        _commit_file(repo, "sub/kept.txt")
        porcelain.add(repo, paths=[str(read_repo_path / ".gitignore")])
    # Untracked file next to tracked ones: listed by itself.
    (read_repo_path / "sub" / "new.txt").write_text("new")
    # Directory without tracked files: one folder entry, as git status does.
    (read_repo_path / "newdir" / "deep").mkdir(parents=True)
    (read_repo_path / "newdir" / "a.txt").write_text("a")
    (read_repo_path / "newdir" / "deep" / "b.txt").write_text("b")
    # Ignored: by pattern, by ignored directory, or holding only ignored files.
    (read_repo_path / "debug.log").write_text("log")
    (read_repo_path / "build").mkdir()
    (read_repo_path / "build" / "out.txt").write_text("out")
    (read_repo_path / "logs").mkdir()
    (read_repo_path / "logs" / "run.log").write_text("log")

    status = versioner.status(read_repo_path)

    assert compare("eq", sorted(status.untracked), ["newdir/", "sub/new.txt"])


def test_status_valid_skips_tracked_symlink_to_directory(versioner: DulwichVersioner, read_repo_path: Path) -> None:
    (read_repo_path / "target").mkdir()
    (read_repo_path / "target" / "file.txt").write_text("content")
    link = read_repo_path / "link"
    link.symlink_to("target")
    with Repo(str(read_repo_path)) as repo:
        porcelain.add(repo, paths=[str(read_repo_path / "target")])
        # porcelain.add follows a link to a folder and indexes link/file.txt; git stores the link itself, as a
        # blob holding its target
        blob = Blob.from_string(os.fsencode(os.readlink(link)))
        repo.object_store.add_object(blob)
        index = repo.open_index()
        index[b"link"] = index_entry_from_stat(os.lstat(link), blob.id)
        index.write()
        porcelain.commit(repo, message=b"msg", author=AUTHOR, committer=AUTHOR)

    assert compare("eq", versioner.status(read_repo_path).is_clean, True)


def test_status_valid_lists_untracked_links_as_files(
    versioner: DulwichVersioner, read_repo_path: Path, tmp_path: Path
) -> None:
    (read_repo_path / "folder").mkdir()
    (read_repo_path / "folder" / "a.txt").write_text("a")
    (read_repo_path / "new_link").symlink_to("folder", target_is_directory=True)
    (tmp_path / "empty").mkdir()
    (read_repo_path / "empty_link").symlink_to(tmp_path / "empty", target_is_directory=True)

    status = versioner.status(read_repo_path)

    # As git: a link is a file, never entered, whether its folder is empty or not
    assert compare("eq", sorted(status.untracked), ["empty_link", "folder/", "new_link"])


@pytest.mark.parametrize(
    "rules, files, expected",
    [
        pytest.param(
            {".gitignore": "logs/*\n!logs/keep.txt\n"},
            ["logs/a.log", "logs/keep.txt"],
            [".gitignore", "logs/"],
            id="contents-rule-lets-a-negation-bring-a-file-back",
        ),
        pytest.param(
            {".gitignore": "logs/**\n!logs/keep.txt\n"},
            ["logs/a/b.log", "logs/keep.txt"],
            [".gitignore", "logs/"],
            id="double-star-contents-rule",
        ),
        pytest.param(
            {".gitignore": "logs/\n!logs/keep.txt\n"},
            ["logs/a.log", "logs/keep.txt"],
            [".gitignore"],
            id="excluded-folder-cannot-be-re-included",
        ),
        pytest.param(
            {"logs/.gitignore": "*\n!keep\n"},
            ["logs/x", "logs/keep"],
            ["logs/"],
            id="folder-ignoring-its-own-contents",
        ),
        pytest.param(
            {".gitignore": "*.tmp\n", "sub/.gitignore": "!keep.tmp\n"},
            ["a.tmp", "sub/a.tmp", "sub/keep.tmp"],
            [".gitignore", "sub/"],
            id="deeper-gitignore-overrides",
        ),
        pytest.param(
            {".git/info/exclude": "secret.txt\n"},
            ["secret.txt", "ok.txt"],
            ["ok.txt"],
            id="info-exclude",
        ),
    ],
)
def test_status_valid_applies_ignore_rules_as_git_does(
    versioner: DulwichVersioner,
    read_repo_path: Path,
    rules: dict[str, str],
    files: list[str],
    expected: list[str],
) -> None:
    _write_files(read_repo_path, rules)
    _write_files(read_repo_path, files)

    status = versioner.status(read_repo_path)

    # Expected lists are what git status prints for the same tree
    assert compare("eq", sorted(status.untracked), expected)


def test_status_valid_lists_untracked_nested_clone_as_folder(versioner: DulwichVersioner, read_repo_path: Path) -> None:
    (read_repo_path / "nested").mkdir()
    Repo.init(str(read_repo_path / "nested")).close()
    (read_repo_path / "sub").mkdir()
    Repo.init(str(read_repo_path / "sub" / "nested"), mkdir=True).close()
    with Repo(str(read_repo_path)) as repo:
        _commit_file(repo, "sub/kept.txt")

    status = versioner.status(read_repo_path)

    # As git: another repository is one folder entry, whether its parent is tracked or not
    assert compare("eq", sorted(status.untracked), ["nested/", "sub/nested/"])


def test_status_valid_a_folder_rule_does_not_hide_a_link(versioner: DulwichVersioner, read_repo_path: Path) -> None:
    (read_repo_path / ".gitignore").write_text("build/\n")
    (read_repo_path / "out").mkdir()
    (read_repo_path / "build").symlink_to("out", target_is_directory=True)

    status = versioner.status(read_repo_path)

    # Git reads a link as a file, so a rule naming only folders does not apply to it
    assert compare("eq", sorted(status.untracked), [".gitignore", "build"])


def test_has_working_tree_changes_valid_stops_at_the_first_untracked_file(read_repo_path: Path) -> None:
    _write_files(read_repo_path, ["new_0.txt", "new_1.txt", "new_2.txt"])
    walks = []
    walk_untracked = DulwichVersioner._iter_untracked_files

    def recorded_walk(repo: Repo) -> object:
        walk = walk_untracked(repo)
        walks.append(walk)
        return walk

    with (
        Repo(str(read_repo_path)) as repo,
        patch.object(DulwichVersioner, "_iter_untracked_files", side_effect=recorded_walk),
    ):
        DulwichVersioner._has_working_tree_changes(repo)

    # The walk was left after its first file: the two others are still to come
    assert compare("eq", len(list(walks[0])), 2)


@pytest.mark.parametrize("bare, expected", [(False, False), (True, True)])
def test_is_bare_valid_reports_repository_kind(
    versioner: DulwichVersioner, tmp_path: Path, bare: bool, expected: bool
) -> None:
    porcelain.init(str(tmp_path), bare=bare).close()
    assert compare("eq", versioner.is_bare(tmp_path), expected)


def test_working_dir_valid_returns_resolved_path(versioner: DulwichVersioner, read_repo_path: Path) -> None:
    assert compare("eq", versioner.working_dir(read_repo_path), str(read_repo_path.resolve()))


def test_working_dir_invalid_bare_repository_raises(versioner: DulwichVersioner, tmp_path: Path) -> None:
    porcelain.init(str(tmp_path), bare=True).close()
    with pytest.raises(VersionerError, match="no working tree"):
        versioner.working_dir(tmp_path)


def test_list_local_branches_valid_returns_sorted_names(versioner: DulwichVersioner, read_repo_path: Path) -> None:
    with Repo(str(read_repo_path)) as repo:
        porcelain.branch_create(repo, "zeta")
        porcelain.branch_create(repo, "alpha")
    default = versioner.current_branch(read_repo_path)
    assert compare("eq", versioner.list_local_branches(read_repo_path), sorted({"alpha", "zeta", default}))


def test_ahead_behind_valid_without_remote_tracking_returns_zero(
    versioner: DulwichVersioner, read_repo_path: Path
) -> None:
    assert compare("eq", versioner.ahead_behind(read_repo_path), (0, 0))


def test_ahead_behind_valid_counts_local_commits(versioner: DulwichVersioner, read_repo_path: Path) -> None:
    branch = versioner.current_branch(read_repo_path)
    with Repo(str(read_repo_path)) as repo:
        # Pin a remote-tracking ref to the current commit, then move forward.
        repo.refs[f"refs/remotes/origin/{branch}".encode()] = repo.head()
        _commit_file(repo, "second.txt")
        _commit_file(repo, "third.txt")
    assert compare("eq", versioner.ahead_behind(read_repo_path), (2, 0))


def test_ahead_behind_valid_counts_remote_commits(versioner: DulwichVersioner, read_repo_path: Path) -> None:
    branch = versioner.current_branch(read_repo_path)
    with Repo(str(read_repo_path)) as repo:
        base = repo.head()
        _commit_file(repo, "remote-only.txt")
        _commit_file(repo, "remote-only-2.txt")
        # Remote is two commits ahead; rewind the local branch to the base.
        repo.refs[f"refs/remotes/origin/{branch}".encode()] = repo.head()
        repo.refs[f"refs/heads/{branch}".encode()] = base
    assert compare("eq", versioner.ahead_behind(read_repo_path), (0, 2))


def test_ahead_behind_valid_counts_diverged_branches(versioner: DulwichVersioner, read_repo_path: Path) -> None:
    branch = versioner.current_branch(read_repo_path)
    with Repo(str(read_repo_path)) as repo:
        base = repo.head()
        _commit_file(repo, "remote-only.txt")
        repo.refs[f"refs/remotes/origin/{branch}".encode()] = repo.head()
        repo.refs[f"refs/heads/{branch}".encode()] = base
        _commit_file(repo, "local-only.txt", "local")
        _commit_file(repo, "local-only-2.txt", "local")
    assert compare("eq", versioner.ahead_behind(read_repo_path), (2, 1))


def test_ahead_behind_invalid_unknown_branch_raises(versioner: DulwichVersioner, read_repo_path: Path) -> None:
    with pytest.raises(BranchNotFoundError):
        versioner.ahead_behind(read_repo_path, "no-such-branch")


@pytest.mark.parametrize("method_name", READ_METHODS)
def test_read_methods_invalid_missing_path_raise_no_such_path(
    versioner: DulwichVersioner, tmp_path: Path, method_name: str
) -> None:
    with pytest.raises(NoSuchRepositoryPathError):
        getattr(versioner, method_name)(tmp_path / "does-not-exist")


@pytest.mark.parametrize("method_name", READ_METHODS)
def test_read_methods_invalid_not_a_repository_raise_not_a_git_repository(
    versioner: DulwichVersioner, tmp_path: Path, method_name: str
) -> None:
    with pytest.raises(NotAGitRepositoryError):
        getattr(versioner, method_name)(tmp_path)


def test_describe_head_valid_returns_branch_name(versioner: DulwichVersioner, read_repo_path: Path) -> None:
    assert compare("eq", versioner.describe_head(read_repo_path), versioner.current_branch(read_repo_path))


def test_describe_head_valid_returns_tag_when_detached(versioner: DulwichVersioner, read_repo_path: Path) -> None:
    versioner.create_tag(read_repo_path, "v1.2.3")
    head = versioner.head_commit_id(read_repo_path)
    (read_repo_path / ".git" / "HEAD").write_text(head + "\n")
    assert compare("eq", versioner.describe_head(read_repo_path), "v1.2.3")


def test_describe_head_valid_returns_short_sha_when_detached_without_tag(
    versioner: DulwichVersioner, read_repo_path: Path
) -> None:
    head = versioner.head_commit_id(read_repo_path)
    (read_repo_path / ".git" / "HEAD").write_text(head + "\n")
    assert compare("eq", versioner.describe_head(read_repo_path), head[:7])


def test_read_file_valid_returns_committed_content(versioner: DulwichVersioner, read_repo_path: Path) -> None:
    (read_repo_path / "tracked.txt").write_text("locally modified")
    assert compare("eq", versioner.read_file(read_repo_path, "tracked.txt"), b"content")


def test_read_file_valid_reads_nested_path(versioner: DulwichVersioner, read_repo_path: Path) -> None:
    with Repo(str(read_repo_path)) as repo:
        _commit_file(repo, "sub/nested.txt", "nested content")
    assert compare("eq", versioner.read_file(read_repo_path, "sub/nested.txt"), b"nested content")


def test_read_file_valid_unknown_path_returns_none(versioner: DulwichVersioner, read_repo_path: Path) -> None:
    assert compare("eq", versioner.read_file(read_repo_path, "nope.txt"), None)


@pytest.mark.parametrize("revision, expected", [("before", b"content"), ("HEAD", b"after")])
def test_read_file_valid_reads_from_a_revision(
    versioner: DulwichVersioner, read_repo_path: Path, revision: str, expected: bytes
) -> None:
    versioner.create_tag(read_repo_path, "before")
    with Repo(str(read_repo_path)) as repo:
        _commit_file(repo, "tracked.txt", "after")
    assert compare("eq", versioner.read_file(read_repo_path, "tracked.txt", revision), expected)


def test_read_file_invalid_unknown_revision_raises(versioner: DulwichVersioner, read_repo_path: Path) -> None:
    with pytest.raises(VersionerError, match="Unknown revision"):
        versioner.read_file(read_repo_path, "tracked.txt", "no-such-rev")
