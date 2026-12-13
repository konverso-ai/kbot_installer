"""Tests for the storage_provider module."""

from pathlib import Path

import pytest

from git.provider.base import ProviderBase
from git.provider.errors import ProviderError
from git.provider.storage_provider import StorageProvider
from utils.utils_for_unit_tests import compare


def test_storageprovider_valid_inherits_from_provider_base() -> None:
    """StorageProvider derives from ProviderBase."""
    assert compare("eq", issubclass(StorageProvider, ProviderBase), True)


@pytest.mark.parametrize(("attribute", "expected"), [("name", "storage"), ("branch", "master"), ("base_url", "")])
def test_storageprovider_valid_class_attributes(attribute: str, expected: str) -> None:
    """Class level defaults are the storage ones."""
    assert compare("eq", getattr(StorageProvider, attribute), expected)


@pytest.mark.parametrize(
    ("branches", "expected"),
    [(None, []), (["release", "stable"], ["release", "stable"])],
    ids=["default_empty", "overridden"],
)
def test_storageprovider_valid_init_branches(mock_storage, branches: list[str] | None, expected: list[str]) -> None:
    """branches defaults to the class fallback list and can be overridden."""
    assert compare("eq", StorageProvider(mock_storage, branches=branches).branches, expected)


def test_getname_valid_returns_storage(mock_storage) -> None:
    """get_name returns the provider name."""
    assert compare("eq", StorageProvider(mock_storage).get_name(), "storage")


def test_getbranch_valid_default_before_clone(mock_storage) -> None:
    """get_branch returns the default branch before any clone."""
    assert compare("eq", StorageProvider(mock_storage).get_branch(), "master")


def test_getbranch_valid_branch_after_clone(
    tmp_path: Path, mock_storage, mock_build_object_key, mock_storage_log
) -> None:
    """get_branch returns the branch cloned last."""
    provider = StorageProvider(mock_storage)
    provider.clone_and_checkout("repo", tmp_path / "repo", branch="dev")
    assert compare("eq", provider.get_branch(), "dev")


def test_cloneandcheckout_valid_downloads_object_key(
    tmp_path: Path, mock_storage, mock_build_object_key, mock_storage_log
) -> None:
    """The archive key is downloaded into the target's parent directory."""
    StorageProvider(mock_storage).clone_and_checkout("repo", tmp_path / "repo", branch="dev")
    mock_storage.download.assert_called_once_with("object/key", str(tmp_path))


@pytest.mark.parametrize(
    ("branch", "commit_id", "expected_branch"),
    [("dev", "abc", "dev"), (None, None, "master")],
    ids=["explicit_branch_and_commit", "default_branch"],
)
def test_cloneandcheckout_valid_builds_key_from_branch_and_commit(
    tmp_path: Path,
    mock_storage,
    mock_build_object_key,
    mock_storage_log,
    branch: str | None,
    commit_id: str | None,
    expected_branch: str,
) -> None:
    """The key is built from the branch (default master) and commit."""
    StorageProvider(mock_storage).clone_and_checkout("repo", tmp_path / "repo", branch=branch, commit_id=commit_id)
    mock_build_object_key.assert_called_once_with("repo", expected_branch, commit_id)


def test_cloneandcheckout_valid_creates_parent_directory(
    tmp_path: Path, mock_storage, mock_build_object_key, mock_storage_log
) -> None:
    """The target's parent directory is created."""
    target = tmp_path / "a" / "repo"
    StorageProvider(mock_storage).clone_and_checkout("repo", str(target))
    assert compare("eq", target.parent.is_dir(), True)


@pytest.mark.parametrize(
    ("error", "message"),
    [
        pytest.param(RuntimeError("download failed"), "Failed to clone repository 'repo' from storage", id="wrapped"),
        pytest.param(ProviderError("already provider error"), "^already provider error$", id="provider_error_kept"),
    ],
)
def test_cloneandcheckout_invalid_download_failure(
    tmp_path: Path, mock_storage, mock_build_object_key, mock_storage_log, error: Exception, message: str
) -> None:
    """Download failures surface as ProviderError, existing ones untouched."""
    mock_storage.download.side_effect = error
    with pytest.raises(ProviderError, match=message):
        StorageProvider(mock_storage).clone_and_checkout("repo", tmp_path / "repo")


def test_getlatestbuild_valid_reads_description_key(
    mock_storage, mock_product, mock_build_latest_description_key, mock_storage_log
) -> None:
    """The description published next to the archive is read."""
    StorageProvider(mock_storage).get_latest_build("repo", "dev")
    mock_storage.get.assert_called_once_with("description/key")


def test_getlatestbuild_valid_default_branch_is_master(
    mock_storage, mock_product, mock_build_latest_description_key, mock_storage_log
) -> None:
    """The branch defaults to master."""
    StorageProvider(mock_storage).get_latest_build("repo")
    mock_build_latest_description_key.assert_called_once_with("repo", "master")


def test_getlatestbuild_valid_returns_parsed_build(
    mock_storage, mock_product, mock_build_latest_description_key, mock_storage_log
) -> None:
    """The build of the parsed description is returned."""
    mock_storage.get.return_value = "{}"
    build = StorageProvider(mock_storage).get_latest_build("repo", "dev")
    assert compare("is", build, mock_product.from_json.return_value.build)


@pytest.mark.parametrize(
    ("content", "error"),
    [
        pytest.param(None, None, id="missing_description"),
        pytest.param("not json", ValueError("bad"), id="value_error"),
        pytest.param("not json", TypeError("bad"), id="type_error"),
    ],
)
def test_getlatestbuild_valid_unknown_build_is_none(
    mock_storage, mock_product, mock_build_latest_description_key, mock_storage_log, content, error
) -> None:
    """A missing or unreadable description yields None."""
    mock_storage.get.return_value = content
    mock_product.from_json.side_effect = error
    assert compare("is", StorageProvider(mock_storage).get_latest_build("repo", "dev"), None)


def test_getlatestbuild_invalid_storage_error_wrapped(
    mock_storage, mock_product, mock_build_latest_description_key, mock_storage_log
) -> None:
    """A storage failure is reported as a ProviderError."""
    mock_storage.get.side_effect = RuntimeError("network down")
    with pytest.raises(ProviderError, match="network down"):
        StorageProvider(mock_storage).get_latest_build("repo", "dev")


@pytest.mark.parametrize(
    ("outcome", "expected"),
    [(True, True), (False, False), (RuntimeError("check failed"), False)],
    ids=["exists", "missing", "error"],
)
def test_remoteexists_valid_uses_exists_when_available(
    make_exists_storage, mock_build_object_key, mock_storage_log, outcome: object, expected: bool  # noqa: FBT001
) -> None:
    """A backend exposing ``exists`` is asked directly; errors mean False."""
    assert compare("eq", StorageProvider(make_exists_storage(outcome)).remote_exists("repo"), expected)


def test_remoteexists_valid_passes_object_key_to_exists(make_exists_storage, mock_build_object_key, mock_storage_log) -> None:
    """The master archive key is checked."""
    storage = make_exists_storage(True)
    StorageProvider(storage).remote_exists("repo")
    assert compare("eq", storage.calls, ["object/key"])


@pytest.mark.parametrize(("content", "expected"), [("content", True), (None, False)])
def test_remoteexists_valid_falls_back_to_get(
    mock_storage, mock_build_object_key, mock_storage_log, content: str | None, expected: bool  # noqa: FBT001
) -> None:
    """Without ``exists`` the object is read; existing means non-None."""
    mock_storage.get.return_value = content
    assert compare("eq", StorageProvider(mock_storage).remote_exists("repo"), expected)


def test_remoteexists_valid_get_failure_is_false(mock_storage, mock_build_object_key, mock_storage_log) -> None:
    """A failing read means the repository does not exist."""
    mock_storage.get.side_effect = RuntimeError("down")
    assert compare("eq", StorageProvider(mock_storage).remote_exists("repo"), False)  # noqa: FBT003
