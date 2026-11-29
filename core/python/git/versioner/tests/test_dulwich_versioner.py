"""Unit tests for the Dulwich versioner: dulwich is mocked at its use site."""

from contextlib import suppress
from pathlib import Path

import pytest
from dulwich.diff_tree import CHANGE_ADD, CHANGE_DELETE, CHANGE_MODIFY, TreeChange, TreeEntry
from dulwich.errors import GitProtocolError, NotGitRepository
from dulwich.objects import Blob, Tag
from dulwich.porcelain import Error as DulwichPorcelainError
from dulwich.porcelain import GitStatus
from pytest_mock import MockerFixture

from git.versioner.author import Author
from git.versioner.base import VersionerBase
from git.versioner.dulwich_versioner import (
    DEFAULT_AUTHOR,
    DulwichVersioner,
    _has_non_ignored_file,
    _is_untracked_directory,
    _tracked_directories,
    _untracked_paths,
)
from git.versioner.errors import (
    BranchNotFoundError,
    DetachedHeadError,
    MergeConflictError,
    NoSuchRepositoryPathError,
    NotAGitRepositoryError,
    RemoteNotFoundError,
    VersionerError,
)
from git.versioner.pull_result import PullResult
from git.versioner.status import RepoStatus
from utils.utils_for_unit_tests import compare

MODULE = "git.versioner.dulwich_versioner"
CLEAN_STAGED = {"add": [], "delete": [], "modify": []}
HEAD_REF = b"refs/remotes/origin/HEAD"
DULWICH_ERRORS = [GitProtocolError("boom"), DulwichPorcelainError("boom")]


def _write(root: Path, *names: str) -> None:
    """Create the given files (and their directories) under ``root``."""
    for name in names:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x")


# --- _tracked_directories ---


def test_trackeddirectories_valid_collects_every_parent_directory() -> None:
    assert compare("eq", _tracked_directories([b"a/b/c.txt", b"top.txt"]), {"", "a", "a/b"})


# --- _has_non_ignored_file ---


@pytest.mark.parametrize(
    "files, ignored, expected",
    [
        pytest.param(["new.txt"], [], True, id="plain-file"),
        pytest.param(["sub/deep/new.txt"], [], True, id="nested-file"),
        pytest.param(["debug.log"], ["d/debug.log"], False, id="only-ignored-file"),
        pytest.param([], [], False, id="empty-directory"),
    ],
)
def test_hasnonignoredfile_valid_scans_directory(
    mock_ignore_manager, tmp_path: Path, files: list[str], ignored: list[str], expected: bool
) -> None:
    _write(tmp_path / "d", *files)
    (tmp_path / "d").mkdir(exist_ok=True)
    mock_ignore_manager.is_ignored.side_effect = lambda rel: rel in ignored
    assert compare("eq", _has_non_ignored_file(str(tmp_path / "d"), "d", mock_ignore_manager), expected)


def test_hasnonignoredfile_valid_unreadable_directory_is_reported(mock_ignore_manager, tmp_path: Path) -> None:
    assert compare("eq", _has_non_ignored_file(str(tmp_path / "missing"), "missing", mock_ignore_manager), True)


# --- _is_untracked_directory ---


@pytest.mark.parametrize(
    "index, files, ignored, expected",
    [
        pytest.param([b"d"], ["f.txt"], [], False, id="tracked-entry"),
        pytest.param([], ["f.txt"], [], True, id="holds-a-file"),
        pytest.param([], ["f.txt"], ["d/"], False, id="directory-ignored"),
        pytest.param([], ["f.log"], ["d/f.log"], False, id="only-ignored-files"),
    ],
)
def test_isuntrackeddirectory_valid_tells_untracked_directories(
    mock_ignore_manager, tmp_path: Path, index: list[bytes], files: list[str], ignored: list[str], expected: bool
) -> None:
    _write(tmp_path / "d", *files)
    mock_ignore_manager.is_ignored.side_effect = lambda rel: rel in ignored
    assert compare("eq", _is_untracked_directory(str(tmp_path / "d"), "d", index, mock_ignore_manager), expected)


# --- _untracked_paths ---


def test_untrackedpaths_valid_lists_files_then_directories(
    mocker: MockerFixture, mock_repo, mock_ignore_manager, tmp_path: Path
) -> None:
    _write(
        tmp_path,
        "tracked/a.txt",
        "tracked/new.txt",
        "tracked/skip.log",
        "newdir/x.txt",
        "nested/inner/.git/HEAD",
        "nested/inner/file.txt",
        "pruned/p.txt",
        "top.txt",
        ".git/config",
    )
    mock_repo.path = f"{tmp_path}/"
    mock_repo.open_index.return_value = [b"tracked/a.txt", b"top.txt"]
    mock_ignore_manager.is_ignored.side_effect = lambda rel: rel == "tracked/skip.log"
    mock_ignore_manager.may_prune_directory.side_effect = lambda rel: rel == "pruned/"
    mocker.patch(f"{MODULE}.IgnoreFilterManager.from_repo", return_value=mock_ignore_manager)

    result = _untracked_paths(mock_repo)

    assert compare("eq", sorted(result), ["nested/", "newdir/", "tracked/new.txt"])


# --- construction ---


def test_dulwichversioner_valid_is_a_versioner_base() -> None:
    assert compare("eq", issubclass(DulwichVersioner, VersionerBase), True)


def test_getauth_valid_returns_given_auth(mock_auth) -> None:
    assert compare("is", DulwichVersioner(auth=mock_auth)._get_auth(), mock_auth)


def test_getauth_valid_defaults_to_none(versioner: DulwichVersioner) -> None:
    assert compare("is", versioner._get_auth(), None)


def test_getremotekwargs_valid_without_auth_is_empty(versioner: DulwichVersioner) -> None:
    assert compare("eq", versioner._get_remote_kwargs(), {})


def test_getremotekwargs_valid_uses_auth(mock_auth) -> None:
    assert compare("eq", DulwichVersioner(auth=mock_auth)._get_remote_kwargs(), {"username": "user", "password": "pass"})


def test_dulwichremotekwargs_valid_returns_auth_kwargs(mock_auth) -> None:
    assert compare("eq", DulwichVersioner(auth=mock_auth)._dulwich_remote_kwargs(), {"username": "user", "password": "pass"})


@pytest.mark.parametrize("render", [str, repr])
def test_dulwichversioner_valid_text_forms_name_the_class(versioner: DulwichVersioner, render) -> None:
    assert compare("in", "DulwichVersioner", render(versioner))


# --- _get_repository / _open_repository ---


def test_getrepository_invalid_missing_path_raises(versioner: DulwichVersioner, tmp_path: Path) -> None:
    with pytest.raises(NoSuchRepositoryPathError):
        versioner._get_repository(tmp_path / "missing")


def test_getrepository_invalid_not_a_repository_raises(
    mocker: MockerFixture, versioner: DulwichVersioner, tmp_path: Path
) -> None:
    mocker.patch(f"{MODULE}.Repo", autospec=True, side_effect=NotGitRepository("nope"))
    with pytest.raises(NotAGitRepositoryError):
        versioner._get_repository(tmp_path)


def test_getrepository_valid_returns_opened_repository(
    mocker: MockerFixture, versioner: DulwichVersioner, mock_repo, tmp_path: Path
) -> None:
    mocker.patch(f"{MODULE}.Repo", autospec=True, return_value=mock_repo)
    assert compare("is", versioner._get_repository(tmp_path), mock_repo)


def test_openrepository_valid_yields_the_repository(versioner: DulwichVersioner, stub_repository, mock_repo) -> None:
    with versioner._open_repository("/r") as repo:
        assert_same = repo
    assert compare("is", assert_same, mock_repo)


def test_openrepository_valid_closes_repository(versioner: DulwichVersioner, stub_repository, mock_repo) -> None:
    with versioner._open_repository("/r"):
        pass
    mock_repo.close.assert_called_once_with()


def test_openrepository_invalid_closes_repository_on_error(
    versioner: DulwichVersioner, stub_repository, mock_repo
) -> None:
    with suppress(RuntimeError), versioner._open_repository("/r"):
        raise RuntimeError("boom")
    mock_repo.close.assert_called_once_with()


# --- status helpers ---


def test_gitstatus_valid_replaces_untracked_with_fast_scan(
    mocker: MockerFixture, versioner: DulwichVersioner, mock_porcelain, mock_repo
) -> None:
    mock_porcelain.status.return_value = GitStatus(staged=CLEAN_STAGED, unstaged=[], untracked=["slow"])
    mocker.patch(f"{MODULE}._untracked_paths", autospec=True, return_value=["fast"])
    assert compare("eq", versioner._git_status(mock_repo).untracked, ["fast"])


@pytest.mark.parametrize(
    "staged, unstaged, untracked, expected",
    [
        pytest.param(CLEAN_STAGED, [], [], False, id="clean"),
        pytest.param({"add": [b"a"], "delete": [], "modify": []}, [], [], True, id="staged"),
        pytest.param(CLEAN_STAGED, [b"u"], [], True, id="unstaged"),
        pytest.param(CLEAN_STAGED, [], ["x"], True, id="untracked"),
    ],
)
def test_hasworkingtreechanges_valid_reports_any_change(
    mocker: MockerFixture, mock_repo, staged: dict, unstaged: list, untracked: list, expected: bool
) -> None:
    mocker.patch.object(
        DulwichVersioner, "_git_status", return_value=GitStatus(staged=staged, unstaged=unstaged, untracked=untracked)
    )
    assert compare("eq", DulwichVersioner._has_working_tree_changes(mock_repo), expected)


@pytest.mark.parametrize(
    "changes, expected",
    [({"add": [], "delete": [], "modify": []}, False), ({"add": [b"a"], "delete": [], "modify": []}, True)],
)
def test_hasstagedchanges_valid_reports_index_differences(
    mock_porcelain, mock_repo, changes: dict, expected: bool
) -> None:
    mock_porcelain.get_tree_changes.return_value = changes
    assert compare("eq", DulwichVersioner._has_staged_changes(mock_repo), expected)


# --- _get_current_branch_name ---


@pytest.mark.parametrize(
    "chain, expected",
    [
        ([b"HEAD", b"refs/heads/main"], "main"),
        ([b"HEAD", b"refs/heads/feature/x"], "feature/x"),
    ],
)
def test_getcurrentbranchname_valid_returns_branch(
    versioner: DulwichVersioner, mock_repo, chain: list[bytes], expected: str
) -> None:
    mock_repo.refs.follow.return_value = (chain, b"sha")
    assert compare("eq", versioner._get_current_branch_name(mock_repo), expected)


@pytest.mark.parametrize("chain", [[b"HEAD"], []], ids=["detached", "empty-chain"])
def test_getcurrentbranchname_invalid_detached_head_raises(
    versioner: DulwichVersioner, mock_repo, chain: list[bytes]
) -> None:
    mock_repo.refs.follow.return_value = (chain, b"sha")
    with pytest.raises(DetachedHeadError):
        versioner._get_current_branch_name(mock_repo)


# --- _decode_paths ---


@pytest.mark.parametrize(
    "paths, expected",
    [([b"a", "b"], ["a", "b"]), (None, []), ([], [])],
)
def test_decodepaths_valid_returns_strings(paths: object, expected: list[str]) -> None:
    assert compare("eq", DulwichVersioner._decode_paths(paths), expected)


# --- head_commit_id / current_branch / describe_head ---


def test_headcommitid_valid_returns_hex(versioner: DulwichVersioner, stub_repository, mock_repo) -> None:
    mock_repo.head.return_value = b"abc123"
    assert compare("eq", versioner.head_commit_id("/r"), "abc123")


def test_headcommitid_invalid_without_commit_raises(versioner: DulwichVersioner, stub_repository, mock_repo) -> None:
    mock_repo.head.side_effect = KeyError(b"HEAD")
    with pytest.raises(VersionerError, match="no HEAD commit"):
        versioner.head_commit_id("/r")


def test_currentbranch_valid_returns_branch_name(versioner: DulwichVersioner, stub_repository, mock_repo) -> None:
    mock_repo.refs.follow.return_value = ([b"HEAD", b"refs/heads/dev"], b"sha")
    assert compare("eq", versioner.current_branch("/r"), "dev")


def test_describehead_valid_returns_branch_name(versioner: DulwichVersioner, stub_repository, mock_repo) -> None:
    mock_repo.refs.follow.return_value = ([b"HEAD", b"refs/heads/dev"], b"sha")
    assert compare("eq", versioner.describe_head("/r"), "dev")


def test_describehead_valid_detached_returns_tag(
    versioner: DulwichVersioner, stub_repository, mock_repo, mock_porcelain
) -> None:
    mock_repo.refs.follow.return_value = ([b"HEAD"], b"sha")
    mock_repo.head.return_value = b"1234567890"
    mock_porcelain.tag_list.return_value = [b"v1"]
    mock_repo.refs.__getitem__.return_value = b"1234567890"
    mock_repo.__getitem__.return_value = object()
    assert compare("eq", versioner.describe_head("/r"), "v1")


def test_describehead_valid_detached_without_tag_returns_short_sha(
    versioner: DulwichVersioner, stub_repository, mock_repo, mock_porcelain
) -> None:
    mock_repo.refs.follow.return_value = ([b"HEAD"], b"sha")
    mock_repo.head.return_value = b"1234567890"
    mock_porcelain.tag_list.return_value = []
    assert compare("eq", versioner.describe_head("/r"), "1234567")


def test_describehead_invalid_unborn_head_raises(versioner: DulwichVersioner, stub_repository, mock_repo) -> None:
    mock_repo.refs.follow.return_value = ([b"HEAD"], None)
    mock_repo.head.side_effect = KeyError(b"HEAD")
    with pytest.raises(VersionerError, match="no commit yet"):
        versioner.describe_head("/r")


@pytest.fixture
def make_tag(mocker: MockerFixture):
    """Build an annotated tag mock pointing at a given commit id.

    Replaces: dulwich.objects.Tag (instance).
    Kind: data.
    Behaviour: ``object`` is ``(Commit, commit_id)``.
    Not exercised: real tag parsing.
    Scope: function (cheap factory).
    """

    def _make(commit_id: bytes):
        tag = mocker.create_autospec(Tag, instance=True)
        tag.object = (None, commit_id)
        return tag

    return _make


@pytest.mark.parametrize(
    "tags, target, annotated, expected",
    [
        pytest.param([b"v1"], b"sha", False, "v1", id="lightweight"),
        pytest.param([b"v1"], b"tagobj", True, "v1", id="annotated"),
        pytest.param([b"v1"], b"other", False, None, id="no-match"),
        pytest.param([], b"sha", False, None, id="no-tags"),
    ],
)
def test_tagpointingat_valid_resolves_tag_to_commit(
    mock_porcelain, mock_repo, make_tag, tags: list, target: bytes, annotated: bool, expected: str | None
) -> None:
    mock_porcelain.tag_list.return_value = tags
    mock_repo.refs.__getitem__.return_value = target
    mock_repo.__getitem__.return_value = make_tag(b"sha") if annotated else object()
    assert compare("eq", DulwichVersioner._tag_pointing_at(mock_repo, b"sha"), expected)


# --- read_file ---


@pytest.fixture
def mock_blob(mocker: MockerFixture, mock_repo):
    """Make ``mock_repo[blob_id]`` return a blob holding ``b"data"``.

    Replaces: dulwich.objects.Blob (instance).
    Kind: stub.
    Behaviour: ``data`` is ``b"data"``.
    Not exercised: real object storage.
    Scope: function (cheap).
    """
    blob = mocker.create_autospec(Blob, instance=True)
    blob.data = b"data"
    mock_repo.__getitem__.return_value = blob
    return blob


def test_readfile_valid_returns_blob_content(
    mocker: MockerFixture, versioner: DulwichVersioner, stub_repository, mock_blob
) -> None:
    mocker.patch(f"{MODULE}.parse_commit", autospec=True)
    mocker.patch(f"{MODULE}.tree_lookup_path", autospec=True, return_value=(0, b"blob"))
    assert compare("eq", versioner.read_file("/r", "a.txt"), b"data")


def test_readfile_valid_unknown_path_returns_none(
    mocker: MockerFixture, versioner: DulwichVersioner, stub_repository
) -> None:
    mocker.patch(f"{MODULE}.parse_commit", autospec=True)
    mocker.patch(f"{MODULE}.tree_lookup_path", autospec=True, side_effect=KeyError(b"a.txt"))
    assert compare("is", versioner.read_file("/r", "a.txt"), None)


@pytest.mark.parametrize("error", [KeyError("rev"), ValueError("rev")])
def test_readfile_invalid_unknown_revision_raises(
    mocker: MockerFixture, versioner: DulwichVersioner, stub_repository, error: Exception
) -> None:
    mocker.patch(f"{MODULE}.parse_commit", autospec=True, side_effect=error)
    with pytest.raises(VersionerError, match="Unknown revision"):
        versioner.read_file("/r", "a.txt", "nope")


# --- remote_url ---


def test_remoteurl_valid_returns_configured_url(
    mocker: MockerFixture, versioner: DulwichVersioner, stub_repository, mock_repo
) -> None:
    mock_repo.get_config.return_value.get.return_value = b"git@host:repo.git"
    assert compare("eq", versioner.remote_url("/r"), "git@host:repo.git")


def test_remoteurl_invalid_unknown_remote_raises(versioner: DulwichVersioner, stub_repository, mock_repo) -> None:
    mock_repo.get_config.return_value.get.side_effect = KeyError("url")
    with pytest.raises(RemoteNotFoundError):
        versioner.remote_url("/r", "nope")


# --- status ---


@pytest.mark.parametrize(
    "raw, expected",
    [
        pytest.param(
            GitStatus(
                staged={"add": [b"a"], "delete": [b"d"], "modify": [b"m"]}, unstaged=[b"u"], untracked=["t"]
            ),
            RepoStatus(
                staged_added=["a"], staged_deleted=["d"], staged_modified=["m"], unstaged=["u"], untracked=["t"]
            ),
            id="all-kinds",
        ),
        pytest.param(GitStatus(staged=None, unstaged=None, untracked=None), RepoStatus(), id="empty"),
    ],
)
def test_status_valid_decodes_every_kind(
    mocker: MockerFixture, versioner: DulwichVersioner, stub_repository, raw: GitStatus, expected: RepoStatus
) -> None:
    mocker.patch.object(DulwichVersioner, "_git_status", return_value=raw)
    assert compare("eq", versioner.status("/r"), expected)


@pytest.mark.parametrize("error", DULWICH_ERRORS)
def test_status_invalid_wraps_dulwich_error(
    mocker: MockerFixture, versioner: DulwichVersioner, stub_repository, error: Exception
) -> None:
    mocker.patch.object(DulwichVersioner, "_git_status", side_effect=error)
    with pytest.raises(VersionerError, match="Failed to read repository status"):
        versioner.status("/r")


# --- is_bare / working_dir ---


@pytest.mark.parametrize("bare", [True, False])
def test_isbare_valid_reports_repository_kind(versioner: DulwichVersioner, stub_repository, mock_repo, bare: bool) -> None:
    mock_repo.bare = bare
    assert compare("eq", versioner.is_bare("/r"), bare)


def test_workingdir_valid_returns_resolved_path(
    versioner: DulwichVersioner, stub_repository, mock_repo, tmp_path: Path
) -> None:
    mock_repo.path = str(tmp_path)
    assert compare("eq", versioner.working_dir("/r"), str(tmp_path.resolve()))


def test_workingdir_invalid_bare_repository_raises(versioner: DulwichVersioner, stub_repository, mock_repo) -> None:
    mock_repo.bare = True
    with pytest.raises(VersionerError, match="no working tree"):
        versioner.working_dir("/r")


# --- branches ---


def test_listlocalbranches_valid_returns_sorted_unique_names(
    versioner: DulwichVersioner, stub_repository, mock_repo
) -> None:
    mock_repo.get_refs.return_value = {
        b"refs/heads/b": b"1",
        b"refs/heads/a": b"2",
        b"refs/remotes/origin/c": b"3",
    }
    assert compare("eq", versioner.list_local_branches("/r"), ["a", "b"])


def test_listremotetrackingbranches_valid_skips_remote_head(
    versioner: DulwichVersioner, stub_repository, mock_repo
) -> None:
    mock_repo.get_refs.return_value = {
        HEAD_REF: b"1",
        b"refs/remotes/origin/main": b"2",
        b"refs/remotes/origin/dev": b"3",
        b"refs/heads/local": b"4",
    }
    assert compare("eq", versioner.list_remote_tracking_branches("/r"), ["dev", "main"])


@pytest.mark.parametrize(
    "symrefs, expected",
    [
        ({HEAD_REF: b"refs/remotes/origin/main"}, "main"),
        ({}, None),
        ({HEAD_REF: b"refs/heads/main"}, None),
    ],
    ids=["recorded", "missing", "not-a-remote-branch"],
)
def test_defaultremotebranch_valid_reads_recorded_symref(
    versioner: DulwichVersioner, stub_repository, mock_repo, symrefs: dict, expected: str | None
) -> None:
    mock_repo.refs.get_symrefs.return_value = symrefs
    assert compare("eq", versioner.default_remote_branch("/r"), expected)


# --- ahead_behind ---


@pytest.mark.parametrize(
    "refs",
    [
        pytest.param({b"refs/heads/main": b"1"}, id="no-remote-tracking"),
        pytest.param({b"refs/heads/main": b"1", b"refs/remotes/origin/main": b"1"}, id="in-sync"),
    ],
)
def test_aheadbehind_valid_without_difference_returns_zero(
    versioner: DulwichVersioner, stub_repository, mock_repo, refs: dict
) -> None:
    mock_repo.get_refs.return_value = refs
    assert compare("eq", versioner.ahead_behind("/r", "main"), (0, 0))


def test_aheadbehind_valid_counts_both_sides(
    mocker: MockerFixture, versioner: DulwichVersioner, stub_repository, mock_repo
) -> None:
    mock_repo.refs.follow.return_value = ([b"HEAD", b"refs/heads/main"], b"1")
    mock_repo.get_refs.return_value = {b"refs/heads/main": b"1", b"refs/remotes/origin/main": b"2"}
    mocker.patch(f"{MODULE}.find_merge_base", autospec=True, return_value=[b"0"])
    mock_repo.get_walker.side_effect = [[1, 2], [3]]
    assert compare("eq", versioner.ahead_behind("/r"), (2, 1))


def test_aheadbehind_invalid_unknown_branch_raises(versioner: DulwichVersioner, stub_repository, mock_repo) -> None:
    mock_repo.get_refs.return_value = {}
    with pytest.raises(BranchNotFoundError):
        versioner.ahead_behind("/r", "nope")


@pytest.mark.parametrize("error", DULWICH_ERRORS)
def test_aheadbehind_invalid_merge_base_failure_raises(
    mocker: MockerFixture, versioner: DulwichVersioner, stub_repository, mock_repo, error: Exception
) -> None:
    mock_repo.get_refs.return_value = {b"refs/heads/main": b"1", b"refs/remotes/origin/main": b"2"}
    mocker.patch(f"{MODULE}.find_merge_base", autospec=True, side_effect=error)
    with pytest.raises(VersionerError, match="Failed to compare"):
        versioner.ahead_behind("/r", "main")


def test_countcommits_valid_counts_walked_commits(mock_repo) -> None:
    mock_repo.get_walker.return_value = [1, 2, 3]
    assert compare("eq", DulwichVersioner._count_commits(mock_repo, b"tip", [b"base"]), 3)


# --- add / remove ---


@pytest.mark.parametrize(
    "files, expected_paths",
    [(None, "."), (["a.txt", "b.txt"], ["a.txt", "b.txt"])],
    ids=["all", "named"],
)
def test_add_valid_stages_paths(
    versioner: DulwichVersioner, stub_repository, mock_repo, mock_porcelain, files: list | None, expected_paths: object
) -> None:
    versioner.add("/r", files)
    mock_porcelain.add.assert_called_once_with(mock_repo, paths=expected_paths)


@pytest.mark.parametrize("error", DULWICH_ERRORS)
def test_add_invalid_wraps_dulwich_error(
    versioner: DulwichVersioner, stub_repository, mock_porcelain, error: Exception
) -> None:
    mock_porcelain.add.side_effect = error
    with pytest.raises(VersionerError, match="Failed to add files"):
        versioner.add("/r")


def test_remove_valid_removes_paths(
    versioner: DulwichVersioner, stub_repository, mock_repo, mock_porcelain
) -> None:
    versioner.remove("/r", ["a.txt"])
    mock_porcelain.remove.assert_called_once_with(mock_repo, paths=["a.txt"])


def test_remove_valid_empty_list_is_noop(versioner: DulwichVersioner, stub_repository, mock_porcelain) -> None:
    versioner.remove("/r", [])
    mock_porcelain.remove.assert_not_called()


@pytest.mark.parametrize("error", DULWICH_ERRORS)
def test_remove_invalid_wraps_dulwich_error(
    versioner: DulwichVersioner, stub_repository, mock_porcelain, error: Exception
) -> None:
    mock_porcelain.remove.side_effect = error
    with pytest.raises(VersionerError, match="Failed to remove files"):
        versioner.remove("/r", ["a.txt"])


# --- _repo_relative / _split_by_head ---


def test_reporelative_valid_makes_absolute_paths_relative(mock_repo, tmp_path: Path) -> None:
    mock_repo.path = str(tmp_path)
    assert compare(
        "eq",
        DulwichVersioner._repo_relative(mock_repo, ["a.txt", str(tmp_path / "sub" / "b.txt")]),
        ["a.txt", "sub/b.txt"],
    )


def test_reporelative_invalid_path_outside_repository_raises(mock_repo, tmp_path: Path) -> None:
    mock_repo.path = str(tmp_path / "repo")
    with pytest.raises(ValueError, match="not in the subpath"):
        DulwichVersioner._repo_relative(mock_repo, [str(tmp_path / "outside.txt")])


def test_splitbyhead_valid_without_commit_treats_all_as_added(mock_repo) -> None:
    mock_repo.head.side_effect = KeyError(b"HEAD")
    assert compare("eq", DulwichVersioner._split_by_head(mock_repo, ["a", "b"]), ([], ["a", "b"]))


def test_splitbyhead_valid_separates_held_from_added(mocker: MockerFixture, mock_repo) -> None:
    mocker.patch(
        f"{MODULE}.tree_lookup_path",
        autospec=True,
        side_effect=lambda _get, _tree, path: (0, b"x") if path == b"a" else (_ for _ in ()).throw(KeyError(path)),
    )
    assert compare("eq", DulwichVersioner._split_by_head(mock_repo, ["a", "b"]), (["a"], ["b"]))


# --- unstage ---


def test_unstage_valid_empty_list_is_noop(versioner: DulwichVersioner, stub_repository, mock_porcelain) -> None:
    versioner.unstage("/r", [])
    mock_porcelain.restore.assert_not_called()


def test_unstage_valid_restores_paths_held_by_head(
    mocker: MockerFixture, versioner: DulwichVersioner, stub_repository, mock_repo, mock_porcelain
) -> None:
    mocker.patch.object(DulwichVersioner, "_split_by_head", return_value=(["a.txt"], []))
    versioner.unstage("/r", ["a.txt"])
    mock_porcelain.restore.assert_called_once_with(mock_repo, paths=["a.txt"], staged=True, worktree=False)


@pytest.fixture
def mock_index(mocker: MockerFixture, mock_repo):
    """Provide a strict mock of the repository index, returned by ``mock_repo.open_index``.

    Replaces: dulwich.index.Index (instance).
    Kind: mock.
    Behaviour: entries can be deleted and written; nothing is stored.
    Not exercised: real index file handling.
    Scope: function (call history is asserted per test).
    """
    from dulwich.index import Index

    index = mocker.create_autospec(Index, spec_set=True, instance=True)
    mock_repo.open_index.return_value = index
    return index


def test_unstage_valid_drops_added_paths_from_the_index(
    mocker: MockerFixture, versioner: DulwichVersioner, stub_repository, mock_porcelain, mock_index
) -> None:
    mocker.patch.object(DulwichVersioner, "_split_by_head", return_value=([], ["new.txt"]))
    versioner.unstage("/r", ["new.txt"])
    mock_index.__delitem__.assert_called_once_with(b"new.txt")


def test_unstage_valid_writes_the_index_after_dropping_paths(
    mocker: MockerFixture, versioner: DulwichVersioner, stub_repository, mock_porcelain, mock_index
) -> None:
    mocker.patch.object(DulwichVersioner, "_split_by_head", return_value=([], ["new.txt"]))
    versioner.unstage("/r", ["new.txt"])
    mock_index.write.assert_called_once_with()


@pytest.mark.parametrize("error", [*DULWICH_ERRORS, KeyError("x"), ValueError("x")])
def test_unstage_invalid_wraps_failures(
    mocker: MockerFixture, versioner: DulwichVersioner, stub_repository, error: Exception
) -> None:
    mocker.patch.object(DulwichVersioner, "_split_by_head", side_effect=error)
    with pytest.raises(VersionerError, match="Failed to unstage files"):
        versioner.unstage("/r", ["a.txt"])


# --- restore_files / reset_hard ---


def test_restorefiles_valid_restores_working_tree(
    versioner: DulwichVersioner, stub_repository, mock_repo, mock_porcelain
) -> None:
    versioner.restore_files("/r", ["a.txt"])
    mock_porcelain.restore.assert_called_once_with(mock_repo, paths=["a.txt"], staged=False, worktree=True)


def test_restorefiles_valid_empty_list_is_noop(versioner: DulwichVersioner, stub_repository, mock_porcelain) -> None:
    versioner.restore_files("/r", [])
    mock_porcelain.restore.assert_not_called()


@pytest.mark.parametrize("error", DULWICH_ERRORS)
def test_restorefiles_invalid_wraps_dulwich_error(
    versioner: DulwichVersioner, stub_repository, mock_porcelain, error: Exception
) -> None:
    mock_porcelain.restore.side_effect = error
    with pytest.raises(VersionerError, match="Failed to restore files"):
        versioner.restore_files("/r", ["a.txt"])


def test_resethard_valid_resets_to_treeish(
    versioner: DulwichVersioner, stub_repository, mock_repo, mock_porcelain
) -> None:
    versioner.reset_hard("/r", "v1")
    mock_porcelain.reset.assert_called_once_with(mock_repo, "hard", "v1")


@pytest.mark.parametrize("error", [*DULWICH_ERRORS, KeyError("rev")])
def test_resethard_invalid_wraps_failures(
    versioner: DulwichVersioner, stub_repository, mock_porcelain, error: Exception
) -> None:
    mock_porcelain.reset.side_effect = error
    with pytest.raises(VersionerError, match="reset"):
        versioner.reset_hard("/r")


# --- tags ---


def test_createtag_valid_lightweight_tag(
    versioner: DulwichVersioner, stub_repository, mock_repo, mock_porcelain
) -> None:
    mock_porcelain.tag_list.return_value = []
    versioner.create_tag("/r", "v1")
    mock_porcelain.tag_create.assert_called_once_with(mock_repo, "v1")


def test_createtag_valid_annotated_tag(
    versioner: DulwichVersioner, stub_repository, mock_repo, mock_porcelain
) -> None:
    mock_porcelain.tag_list.return_value = []
    versioner.create_tag("/r", "v1", message="release")
    mock_porcelain.tag_create.assert_called_once_with(
        mock_repo, "v1", author=DEFAULT_AUTHOR.to_bytes(), message=b"release", annotated=True
    )


def test_createtag_invalid_duplicate_raises(versioner: DulwichVersioner, stub_repository, mock_porcelain) -> None:
    mock_porcelain.tag_list.return_value = [b"v1"]
    with pytest.raises(VersionerError, match="already exists"):
        versioner.create_tag("/r", "v1")


@pytest.mark.parametrize("error", DULWICH_ERRORS)
def test_createtag_invalid_wraps_dulwich_error(
    versioner: DulwichVersioner, stub_repository, mock_porcelain, error: Exception
) -> None:
    mock_porcelain.tag_list.return_value = []
    mock_porcelain.tag_create.side_effect = error
    with pytest.raises(VersionerError, match="Failed to create tag"):
        versioner.create_tag("/r", "v1")


def test_listtags_valid_returns_sorted_names(versioner: DulwichVersioner, stub_repository, mock_porcelain) -> None:
    mock_porcelain.tag_list.return_value = [b"z", b"a"]
    assert compare("eq", versioner.list_tags("/r"), ["a", "z"])


# --- fetch ---


def test_fetchorigin_valid_fetches_without_thin_packs(
    mock_auth, mock_repo, mock_porcelain, mocker: MockerFixture
) -> None:
    DulwichVersioner(auth=mock_auth)._fetch_origin(mock_repo)
    mock_porcelain.fetch.assert_called_once_with(
        mock_repo, b"origin", errstream=mocker.ANY, thin_packs=False, username="user", password="pass"
    )


def test_fetchorigin_invalid_missing_origin_raises(
    versioner: DulwichVersioner, mock_repo, mock_porcelain
) -> None:
    mock_porcelain.fetch.side_effect = KeyError(b"origin")
    with pytest.raises(RemoteNotFoundError):
        versioner._fetch_origin(mock_repo)


def test_fetch_valid_fetches_origin(
    mocker: MockerFixture, versioner: DulwichVersioner, stub_repository, mock_repo
) -> None:
    mock_fetch = mocker.patch.object(DulwichVersioner, "_fetch_origin", autospec=True)
    versioner.fetch("/r")
    mock_fetch.assert_called_once_with(versioner, mock_repo)


@pytest.mark.parametrize(
    "error, expected",
    [
        pytest.param(GitProtocolError("x"), VersionerError, id="dulwich"),
        pytest.param(RuntimeError("x"), VersionerError, id="generic"),
        pytest.param(RemoteNotFoundError("x"), RemoteNotFoundError, id="versioner-error-kept"),
    ],
)
def test_fetch_invalid_raises_versioner_error(
    mocker: MockerFixture, versioner: DulwichVersioner, stub_repository, error: Exception, expected: type
) -> None:
    mocker.patch.object(DulwichVersioner, "_fetch_origin", side_effect=error)
    with pytest.raises(expected):
        versioner.fetch("/r")


# --- pull ---


@pytest.fixture
def pullable(mock_repo, mock_porcelain):
    """Set ``mock_repo`` up for a pull of ``origin/main`` onto the checked-out ``main``.

    Replaces: nothing (configures ``mock_repo`` and ``mock_porcelain``).
    Kind: stub.
    Behaviour: the remote branch exists, HEAD is on ``main`` at ``b"old"`` then ``b"new"``,
        and the merge reports no conflict.
    Not exercised: the real fetch and merge.
    Scope: function (mutable mocks).
    """
    mock_repo.get_refs.return_value = {b"refs/remotes/origin/main": b"x"}
    mock_repo.refs.follow.return_value = ([b"HEAD", b"refs/heads/main"], b"old")
    mock_repo.head.side_effect = [b"old", b"new"]
    mock_porcelain.merge.return_value = (None, [])
    return mock_repo


def test_pull_valid_returns_the_pull_result(
    mocker: MockerFixture, versioner: DulwichVersioner, stub_repository, pullable
) -> None:
    mocker.patch.object(DulwichVersioner, "_build_pull_result", return_value=PullResult(new_commit_id="new"))
    assert compare("eq", versioner.pull("/r", "main"), PullResult(new_commit_id="new"))


def test_pull_valid_merges_the_remote_branch(
    mocker: MockerFixture, versioner: DulwichVersioner, stub_repository, pullable, mock_porcelain
) -> None:
    mocker.patch.object(DulwichVersioner, "_build_pull_result")
    versioner.pull("/r", "main")
    mock_porcelain.merge.assert_called_once_with(pullable, "origin/main")


def test_pull_invalid_missing_remote_branch_raises(
    versioner: DulwichVersioner, stub_repository, pullable
) -> None:
    pullable.get_refs.return_value = {}
    with pytest.raises(BranchNotFoundError):
        versioner.pull("/r", "main")


def test_pull_invalid_conflicts_raise(
    versioner: DulwichVersioner, stub_repository, pullable, mock_porcelain
) -> None:
    mock_porcelain.merge.return_value = (None, [b"a.txt"])
    with pytest.raises(MergeConflictError):
        versioner.pull("/r", "main")


def test_pull_invalid_missing_origin_raises(
    versioner: DulwichVersioner, stub_repository, pullable, mock_porcelain
) -> None:
    mock_porcelain.fetch.side_effect = KeyError(b"origin")
    with pytest.raises(RemoteNotFoundError):
        versioner.pull("/r", "main")


@pytest.mark.parametrize("error", [*DULWICH_ERRORS, RuntimeError("boom")])
def test_pull_invalid_wraps_merge_failures(
    versioner: DulwichVersioner, stub_repository, pullable, mock_porcelain, error: Exception
) -> None:
    mock_porcelain.merge.side_effect = error
    with pytest.raises(VersionerError, match="Failed to pull"):
        versioner.pull("/r", "main")


def test_raiseonmergeconflicts_valid_without_conflicts_returns_none() -> None:
    assert compare("is", DulwichVersioner._raise_on_merge_conflicts("main", []), None)


def test_raiseonmergeconflicts_invalid_lists_conflicted_paths() -> None:
    with pytest.raises(MergeConflictError, match=r"2 conflicted file\(s\).*a\.txt, b\.txt"):
        DulwichVersioner._raise_on_merge_conflicts("main", [b"a.txt", b"b.txt"])


def test_headsha_valid_returns_head(mock_repo) -> None:
    mock_repo.head.return_value = b"sha"
    assert compare("eq", DulwichVersioner._head_sha(mock_repo), b"sha")


def test_headsha_valid_unborn_branch_returns_none(mock_repo) -> None:
    mock_repo.head.side_effect = KeyError(b"HEAD")
    assert compare("is", DulwichVersioner._head_sha(mock_repo), None)


@pytest.mark.parametrize(
    "old, new, expected",
    [
        pytest.param(b"same", b"same", PullResult(old_commit_id="same", new_commit_id="same"), id="unchanged"),
        pytest.param(b"old", None, PullResult(old_commit_id="old"), id="no-new-commit"),
    ],
)
def test_buildpullresult_valid_without_new_changes(
    mock_repo, old: bytes, new: bytes | None, expected: PullResult
) -> None:
    assert compare("eq", DulwichVersioner._build_pull_result(mock_repo, old, new), expected)


@pytest.mark.parametrize("old", [b"old", None], ids=["with-old-commit", "unborn-branch"])
def test_buildpullresult_valid_sorts_changes_by_kind(mocker: MockerFixture, mock_repo, old: bytes | None) -> None:
    def entry(path: bytes) -> TreeEntry:
        return TreeEntry(path, 0o100644, b"sha")

    mocker.patch(
        f"{MODULE}.tree_changes",
        autospec=True,
        return_value=[
            TreeChange(CHANGE_ADD, None, entry(b"z.txt")),
            TreeChange(CHANGE_ADD, None, entry(b"b.txt")),
            TreeChange(CHANGE_MODIFY, entry(b"m.txt"), entry(b"m.txt")),
            TreeChange(CHANGE_DELETE, entry(b"d.txt"), None),
        ],
    )
    expected = PullResult(
        old_commit_id="old" if old else None,
        new_commit_id="new",
        added=["b.txt", "z.txt"],
        modified=["m.txt"],
        deleted=["d.txt"],
    )
    assert compare("eq", DulwichVersioner._build_pull_result(mock_repo, old, b"new"), expected)


def test_ensureremotebranchexists_valid_present_ref_returns_none(versioner: DulwichVersioner, mock_repo) -> None:
    mock_repo.get_refs.return_value = {b"refs/remotes/origin/main": b"x"}
    assert compare("is", versioner._ensure_remote_branch_exists(mock_repo, b"refs/remotes/origin/main", "main"), None)


def test_ensureremotebranchexists_invalid_missing_ref_raises(versioner: DulwichVersioner, mock_repo) -> None:
    mock_repo.get_refs.return_value = {}
    with pytest.raises(BranchNotFoundError):
        versioner._ensure_remote_branch_exists(mock_repo, b"refs/remotes/origin/main", "main")


# --- commit ---


def test_commit_valid_without_staged_changes_returns_none(
    mocker: MockerFixture, versioner: DulwichVersioner, stub_repository, mock_porcelain
) -> None:
    mocker.patch.object(DulwichVersioner, "_has_staged_changes", return_value=False)
    assert compare("is", versioner.commit("/r", "msg"), None)


def test_commit_valid_returns_decoded_commit_id(
    mocker: MockerFixture, versioner: DulwichVersioner, stub_repository, mock_porcelain
) -> None:
    mocker.patch.object(DulwichVersioner, "_has_staged_changes", return_value=True)
    mock_porcelain.commit.return_value = b"abc"
    assert compare("eq", versioner.commit("/r", "msg"), "abc")


@pytest.mark.parametrize(
    "author, expected",
    [
        pytest.param(None, DEFAULT_AUTHOR.to_bytes(), id="default"),
        pytest.param(Author(name="Alice", email="a@x.org"), b"Alice <a@x.org>", id="per-call"),
    ],
)
def test_commit_valid_records_author_and_committer(
    mocker: MockerFixture,
    versioner: DulwichVersioner,
    stub_repository,
    mock_repo,
    mock_porcelain,
    author: Author | None,
    expected: bytes,
) -> None:
    mocker.patch.object(DulwichVersioner, "_has_staged_changes", return_value=True)
    mock_porcelain.commit.return_value = b"abc"
    versioner.commit("/r", "msg", author=author)
    mock_porcelain.commit.assert_called_once_with(
        mock_repo, message="msg", author=expected, committer=expected, no_verify=True
    )


@pytest.mark.parametrize("error", DULWICH_ERRORS)
def test_commit_invalid_wraps_dulwich_error(
    mocker: MockerFixture, versioner: DulwichVersioner, stub_repository, mock_porcelain, error: Exception
) -> None:
    mocker.patch.object(DulwichVersioner, "_has_staged_changes", return_value=True)
    mock_porcelain.commit.side_effect = error
    with pytest.raises(VersionerError, match="Failed to commit"):
        versioner.commit("/r", "msg")


# --- push ---


def test_push_valid_pushes_current_branch_to_target(
    mocker: MockerFixture, mock_auth, stub_repository, mock_repo, mock_porcelain
) -> None:
    mock_repo.refs.follow.return_value = ([b"HEAD", b"refs/heads/dev"], b"sha")
    DulwichVersioner(auth=mock_auth).push("/r", "main")
    mock_porcelain.push.assert_called_once_with(
        mock_repo,
        b"origin",
        refspecs=["refs/heads/dev:refs/heads/main"],
        errstream=mocker.ANY,
        username="user",
        password="pass",
    )


def test_push_invalid_detached_head_raises(versioner: DulwichVersioner, stub_repository, mock_repo) -> None:
    mock_repo.refs.follow.return_value = ([b"HEAD"], b"sha")
    with pytest.raises(DetachedHeadError):
        versioner.push("/r", "main")


@pytest.mark.parametrize("error", [*DULWICH_ERRORS, RuntimeError("boom")])
def test_push_invalid_wraps_push_failures(
    versioner: DulwichVersioner, stub_repository, mock_repo, mock_porcelain, error: Exception
) -> None:
    mock_repo.refs.follow.return_value = ([b"HEAD", b"refs/heads/dev"], b"sha")
    mock_porcelain.push.side_effect = error
    with pytest.raises(VersionerError, match="Failed to push"):
        versioner.push("/r", "main")


def test_pushbranches_valid_pushes_same_named_refspecs(
    mocker: MockerFixture, mock_auth, stub_repository, mock_repo, mock_porcelain
) -> None:
    DulwichVersioner(auth=mock_auth).push_branches("/r", ["a", "b"])
    mock_porcelain.push.assert_called_once_with(
        mock_repo,
        b"origin",
        refspecs=["refs/heads/a:refs/heads/a", "refs/heads/b:refs/heads/b"],
        errstream=mocker.ANY,
        username="user",
        password="pass",
    )


def test_pushbranches_valid_empty_list_is_noop(versioner: DulwichVersioner, stub_repository, mock_porcelain) -> None:
    versioner.push_branches("/r", [])
    mock_porcelain.push.assert_not_called()


@pytest.mark.parametrize("error", [*DULWICH_ERRORS, RuntimeError("boom")])
def test_pushbranches_invalid_wraps_push_failures(
    versioner: DulwichVersioner, stub_repository, mock_porcelain, error: Exception
) -> None:
    mock_porcelain.push.side_effect = error
    with pytest.raises(VersionerError, match="Failed to push branches"):
        versioner.push_branches("/r", ["a"])


def test_pushbranches_invalid_keeps_versioner_error(versioner: DulwichVersioner, mocker: MockerFixture) -> None:
    mocker.patch.object(DulwichVersioner, "_get_repository", side_effect=NoSuchRepositoryPathError("x"))
    with pytest.raises(NoSuchRepositoryPathError):
        versioner.push_branches("/r", ["a"])


def test_push_invalid_keeps_versioner_error_of_the_repository(versioner: DulwichVersioner, mocker: MockerFixture) -> None:
    mocker.patch.object(DulwichVersioner, "_get_repository", side_effect=NoSuchRepositoryPathError("x"))
    with pytest.raises(NoSuchRepositoryPathError):
        versioner.push("/r", "main")


# --- clone ---


def test_ensurecleanclonetarget_valid_removes_existing_directory(versioner: DulwichVersioner, tmp_path: Path) -> None:
    _write(tmp_path, "target/f.txt")
    versioner._ensure_clean_clone_target(tmp_path / "target")
    assert compare("eq", (tmp_path / "target").exists(), False)


def test_ensurecleanclonetarget_invalid_leftover_directory_raises(
    mocker: MockerFixture, versioner: DulwichVersioner, tmp_path: Path
) -> None:
    mocker.patch(f"{MODULE}.shutil", autospec=True)
    (tmp_path / "target").mkdir()
    with pytest.raises(VersionerError, match="still exists"):
        versioner._ensure_clean_clone_target(tmp_path / "target")


@pytest.fixture
def stub_clean_target(mocker: MockerFixture):
    """Skip the clone target cleanup.

    Replaces: git.versioner.dulwich_versioner.DulwichVersioner._ensure_clean_clone_target.
    Kind: stub.
    Behaviour: does nothing.
    Not exercised: removal of an existing target.
    Scope: function (patch undone at teardown).
    """
    return mocker.patch.object(DulwichVersioner, "_ensure_clean_clone_target", autospec=True)


def test_clone_valid_returns_the_cloned_repository(
    versioner: DulwichVersioner, stub_clean_target, mock_porcelain, tmp_path: Path
) -> None:
    assert compare("is", versioner.clone("url", tmp_path / "x" / "c"), mock_porcelain.clone.return_value)


@pytest.mark.parametrize(
    "options, extra",
    [
        pytest.param({}, {}, id="defaults"),
        pytest.param({"branch": "dev", "depth": 1}, {"branch": "dev", "depth": 1}, id="branch-and-depth"),
    ],
)
def test_clone_valid_passes_auth_and_options(
    mocker: MockerFixture, mock_auth, stub_clean_target, mock_porcelain, tmp_path: Path, options: dict, extra: dict
) -> None:
    DulwichVersioner(auth=mock_auth).clone("url", tmp_path / "c", **options)
    mock_porcelain.clone.assert_called_once_with(
        "url", str(tmp_path / "c"), errstream=mocker.ANY, username="user", password="pass", **extra
    )


@pytest.mark.parametrize(
    "error, expected",
    [
        pytest.param(GitProtocolError("x"), VersionerError, id="dulwich"),
        pytest.param(RuntimeError("x"), VersionerError, id="generic"),
    ],
)
def test_clone_invalid_wraps_clone_failures(
    versioner: DulwichVersioner, stub_clean_target, mock_porcelain, tmp_path: Path, error: Exception, expected: type
) -> None:
    mock_porcelain.clone.side_effect = error
    with pytest.raises(expected, match="Failed to clone"):
        versioner.clone("url", tmp_path / "c")


def test_clone_invalid_keeps_versioner_error(
    versioner: DulwichVersioner, stub_clean_target, tmp_path: Path
) -> None:
    stub_clean_target.side_effect = VersionerError("still exists")
    with pytest.raises(VersionerError, match="still exists"):
        versioner.clone("url", tmp_path / "c")


# --- list_remote_branches / remote_exists ---


def test_listremotebranches_valid_returns_sorted_branch_names(
    mock_auth, mock_porcelain
) -> None:
    mock_porcelain.ls_remote.return_value.refs = {b"refs/heads/b": b"1", b"refs/heads/a": b"2", b"refs/tags/t": b"3"}
    assert compare("eq", DulwichVersioner(auth=mock_auth).list_remote_branches("url"), ["a", "b"])


def test_listremotebranches_valid_passes_auth_kwargs(mock_auth, mock_porcelain) -> None:
    mock_porcelain.ls_remote.return_value.refs = {}
    DulwichVersioner(auth=mock_auth).list_remote_branches("url")
    mock_porcelain.ls_remote.assert_called_once_with("url", username="user", password="pass")


@pytest.mark.parametrize("error", [*DULWICH_ERRORS, RuntimeError("boom")])
def test_listremotebranches_invalid_wraps_failures(
    versioner: DulwichVersioner, mock_porcelain, error: Exception
) -> None:
    mock_porcelain.ls_remote.side_effect = error
    with pytest.raises(VersionerError, match="Failed to list remote branches"):
        versioner.list_remote_branches("url")


def test_listremotebranches_invalid_keeps_versioner_error(versioner: DulwichVersioner, mocker: MockerFixture) -> None:
    mocker.patch.object(DulwichVersioner, "_dulwich_remote_kwargs", side_effect=VersionerError("x"))
    with pytest.raises(VersionerError, match="^x$"):
        versioner.list_remote_branches("url")


def test_remoteexists_valid_reachable_remote(versioner: DulwichVersioner, mock_porcelain) -> None:
    assert compare("eq", versioner.remote_exists("url"), True)


def test_remoteexists_valid_unreachable_remote(versioner: DulwichVersioner, mock_porcelain) -> None:
    mock_porcelain.ls_remote.side_effect = RuntimeError("down")
    assert compare("eq", versioner.remote_exists("url"), False)


# --- branch helpers ---


def test_getavailablebranches_valid_lists_local_and_remote(versioner: DulwichVersioner, mock_repo) -> None:
    mock_repo.get_refs.return_value = {
        b"refs/heads/main": b"1",
        b"refs/remotes/origin/dev": b"2",
        b"refs/tags/v1": b"3",
    }
    assert compare("eq", versioner._get_available_branches(mock_repo), ["main", "dev"])


@pytest.mark.parametrize(
    "available, expected",
    [
        (["a", "b"], "Version 'x' not found. Available versions: a, b"),
        ([], "Version 'x' not found"),
    ],
)
def test_createbranchnotfounderror_valid_builds_message(
    versioner: DulwichVersioner, available: list[str], expected: str
) -> None:
    assert compare("eq", str(versioner._create_branch_not_found_error("x", available)), expected)


def test_createbranchnotfounderror_valid_is_a_branch_not_found_error(versioner: DulwichVersioner) -> None:
    assert compare("eq", type(versioner._create_branch_not_found_error("x", [])), BranchNotFoundError)


def test_checkoutremotebranch_valid_creates_tracking_branch(
    versioner: DulwichVersioner, mock_repo, mock_porcelain
) -> None:
    versioner._checkout_remote_branch(mock_repo, "dev")
    mock_porcelain.branch_create.assert_called_once_with(mock_repo, "dev", objectish="origin/dev")


def test_checkoutremotebranch_valid_checks_the_branch_out(
    versioner: DulwichVersioner, mock_repo, mock_porcelain
) -> None:
    versioner._checkout_remote_branch(mock_repo, "dev")
    mock_porcelain.checkout.assert_called_once_with(mock_repo, target="dev")


@pytest.mark.parametrize("error", DULWICH_ERRORS)
def test_checkoutremotebranch_invalid_wraps_dulwich_error(
    versioner: DulwichVersioner, mock_repo, mock_porcelain, error: Exception
) -> None:
    mock_porcelain.branch_create.side_effect = error
    with pytest.raises(VersionerError, match="from remote"):
        versioner._checkout_remote_branch(mock_repo, "dev")


def test_checkoutlocalbranch_valid_checks_the_branch_out(
    versioner: DulwichVersioner, mock_repo, mock_porcelain
) -> None:
    versioner._checkout_local_branch(mock_repo, "dev")
    mock_porcelain.checkout.assert_called_once_with(mock_repo, target="dev")


@pytest.mark.parametrize("error", DULWICH_ERRORS)
def test_checkoutlocalbranch_invalid_wraps_dulwich_error(
    versioner: DulwichVersioner, mock_repo, mock_porcelain, error: Exception
) -> None:
    mock_porcelain.checkout.side_effect = error
    with pytest.raises(VersionerError, match="local branch"):
        versioner._checkout_local_branch(mock_repo, "dev")


# --- checkout / select_branch ---


def test_checkout_valid_prefers_the_local_branch(
    versioner: DulwichVersioner, stub_repository, mock_repo, mock_porcelain
) -> None:
    mock_repo.get_refs.return_value = {b"refs/heads/dev": b"1", b"refs/remotes/origin/dev": b"1"}
    versioner.checkout("/r", "dev")
    mock_porcelain.checkout.assert_called_once_with(mock_repo, target="dev")


def test_checkout_valid_creates_branch_from_remote(
    versioner: DulwichVersioner, stub_repository, mock_repo, mock_porcelain
) -> None:
    mock_repo.get_refs.return_value = {b"refs/remotes/origin/dev": b"1"}
    versioner.checkout("/r", "dev")
    mock_porcelain.branch_create.assert_called_once_with(mock_repo, "dev", objectish="origin/dev")


def test_checkout_invalid_unknown_branch_lists_alternatives(
    versioner: DulwichVersioner, stub_repository, mock_repo
) -> None:
    mock_repo.get_refs.return_value = {b"refs/heads/main": b"1"}
    with pytest.raises(BranchNotFoundError, match="Available versions: main"):
        versioner.checkout("/r", "dev")


def test_checkout_invalid_wraps_dulwich_error(versioner: DulwichVersioner, stub_repository, mock_repo) -> None:
    mock_repo.get_refs.side_effect = GitProtocolError("boom")
    with pytest.raises(VersionerError, match="Failed to checkout branch"):
        versioner.checkout("/r", "dev")


@pytest.mark.parametrize(
    "branches, refs, expected",
    [
        pytest.param([], {}, None, id="no-candidates"),
        pytest.param(["a", "b"], {b"refs/heads/b": b"1"}, "b", id="local"),
        pytest.param(["a", "b"], {b"refs/remotes/origin/a": b"1", b"refs/heads/b": b"1"}, "a", id="first-remote"),
        pytest.param(["a"], {}, None, id="none-found"),
    ],
)
def test_selectbranch_valid_returns_first_existing_branch(
    versioner: DulwichVersioner, stub_repository, mock_repo, branches: list, refs: dict, expected: str | None
) -> None:
    mock_repo.get_refs.return_value = refs
    assert compare("eq", versioner.select_branch("/r", branches), expected)


# --- stash / safe_pull ---


def test_stash_valid_without_changes_returns_false(
    mocker: MockerFixture, versioner: DulwichVersioner, stub_repository, mock_porcelain
) -> None:
    mocker.patch.object(DulwichVersioner, "_has_working_tree_changes", return_value=False)
    assert compare("eq", versioner.stash("/r"), False)


def test_stash_valid_with_changes_returns_true(
    mocker: MockerFixture, versioner: DulwichVersioner, stub_repository, mock_porcelain
) -> None:
    mocker.patch.object(DulwichVersioner, "_has_working_tree_changes", return_value=True)
    assert compare("eq", versioner.stash("/r", "msg"), True)


def test_stash_valid_with_changes_pushes_a_stash(
    mocker: MockerFixture, versioner: DulwichVersioner, stub_repository, mock_repo, mock_porcelain
) -> None:
    mocker.patch.object(DulwichVersioner, "_has_working_tree_changes", return_value=True)
    versioner.stash("/r")
    mock_porcelain.stash_push.assert_called_once_with(mock_repo)


@pytest.mark.parametrize("error", DULWICH_ERRORS)
def test_stash_invalid_wraps_dulwich_error(
    mocker: MockerFixture, versioner: DulwichVersioner, stub_repository, error: Exception
) -> None:
    mocker.patch.object(DulwichVersioner, "_has_working_tree_changes", side_effect=error)
    with pytest.raises(VersionerError, match="Failed to stash"):
        versioner.stash("/r")


@pytest.fixture
def mock_pull_steps(mocker: MockerFixture):
    """Mock the stash, pull and stash-restore steps used by ``safe_pull``.

    Replaces: DulwichVersioner.stash, DulwichVersioner.pull, DulwichVersioner._apply_stash_at.
    Kind: mock.
    Behaviour: ``stash`` returns True, ``pull`` returns ``PullResult(new_commit_id="n")``.
    Not exercised: real stashing, fetching and merging.
    Scope: function (call history is asserted per test).
    """
    steps = mocker.MagicMock()
    steps.stash = mocker.patch.object(DulwichVersioner, "stash", autospec=True, return_value=True)
    steps.pull = mocker.patch.object(
        DulwichVersioner, "pull", autospec=True, return_value=PullResult(new_commit_id="n")
    )
    steps.apply = mocker.patch.object(DulwichVersioner, "_apply_stash_at", autospec=True)
    return steps


def test_safepull_valid_returns_the_pull_result(versioner: DulwichVersioner, mock_pull_steps) -> None:
    assert compare("eq", versioner.safe_pull("/r", "main"), PullResult(new_commit_id="n"))


def test_safepull_valid_restores_the_stash(versioner: DulwichVersioner, mock_pull_steps) -> None:
    versioner.safe_pull("/r", "main")
    mock_pull_steps.apply.assert_called_once_with(versioner, "/r")


def test_safepull_valid_without_stash_applies_nothing(versioner: DulwichVersioner, mock_pull_steps) -> None:
    mock_pull_steps.stash.return_value = False
    versioner.safe_pull("/r", "main")
    mock_pull_steps.apply.assert_not_called()


def test_safepull_invalid_pull_failure_restores_the_stash(versioner: DulwichVersioner, mock_pull_steps) -> None:
    mock_pull_steps.pull.side_effect = VersionerError("pull")
    with suppress(VersionerError):
        versioner.safe_pull("/r", "main")
    mock_pull_steps.apply.assert_called_once_with(versioner, "/r")


def test_safepull_invalid_pull_failure_is_reraised(versioner: DulwichVersioner, mock_pull_steps) -> None:
    mock_pull_steps.pull.side_effect = VersionerError("pull")
    with pytest.raises(VersionerError, match="^pull$"):
        versioner.safe_pull("/r", "main")


def test_safepull_invalid_restore_failure_after_pull_failure_is_logged(
    mocker: MockerFixture, versioner: DulwichVersioner, mock_pull_steps
) -> None:
    mock_log = mocker.patch(f"{MODULE}.log", autospec=True)
    mock_pull_steps.pull.side_effect = VersionerError("pull")
    mock_pull_steps.apply.side_effect = RuntimeError("restore")
    with suppress(VersionerError):
        versioner.safe_pull("/r", "main")
    mock_log.warning.assert_called_once_with("Failed to restore stash after pull failure: %s", mocker.ANY)


@pytest.mark.parametrize("error", DULWICH_ERRORS)
def test_safepull_invalid_wraps_dulwich_error(versioner: DulwichVersioner, mock_pull_steps, error: Exception) -> None:
    mock_pull_steps.pull.side_effect = error
    with pytest.raises(VersionerError, match="Failed to perform safe pull"):
        versioner.safe_pull("/r", "main")


def test_applystashat_valid_applies_the_stash_of_the_repository(
    mocker: MockerFixture, versioner: DulwichVersioner, stub_repository, mock_repo
) -> None:
    mock_apply = mocker.patch.object(DulwichVersioner, "_apply_stash", autospec=True)
    versioner._apply_stash_at("/r")
    mock_apply.assert_called_once_with(versioner, mock_repo)


def test_applystash_valid_without_entries_is_noop(versioner: DulwichVersioner, mock_repo, mock_porcelain) -> None:
    mock_porcelain.stash_list.return_value = []
    versioner._apply_stash(mock_repo)
    mock_porcelain.stash_pop.assert_not_called()


def test_applystash_valid_pops_the_latest_stash(versioner: DulwichVersioner, mock_repo, mock_porcelain) -> None:
    mock_porcelain.stash_list.return_value = [object()]
    versioner._apply_stash(mock_repo)
    mock_porcelain.stash_pop.assert_called_once_with(mock_repo)


@pytest.mark.parametrize("error", DULWICH_ERRORS)
def test_applystash_invalid_wraps_dulwich_error(
    versioner: DulwichVersioner, mock_repo, mock_porcelain, error: Exception
) -> None:
    mock_porcelain.stash_list.return_value = [object()]
    mock_porcelain.stash_pop.side_effect = error
    with pytest.raises(VersionerError, match="Failed to apply stash"):
        versioner._apply_stash(mock_repo)
