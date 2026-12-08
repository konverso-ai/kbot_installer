"""Tests for nexus_storage module."""

from pathlib import Path
from typing import Any
from unittest.mock import NonCallableMagicMock

import httpx
import pytest
from pytest_mock import MockerFixture

from service.errors import NexusHttpError
from service.nexus_file import NexusFile
from storage.nexus_storage import NexusStorage
from utils.utils_for_unit_tests import compare


def test_nexusstorage_valid_sets_attributes(nexus_storage: NexusStorage) -> None:
    """Constructor stores domain, repository and auth."""
    assert compare(
        "eq",
        (nexus_storage.domain, nexus_storage.repository, nexus_storage._auth),
        ("konverso.ai", "kbot_raw", None),
    )


def test_nexusstorage_valid_builds_service_with_auth(
    mocker: MockerFixture, mock_nexus_service_class: NonCallableMagicMock
) -> None:
    """Constructor builds the NexusService with host and auth."""
    auth = mocker.create_autospec(httpx.Auth, instance=True, spec_set=True)
    NexusStorage("konverso.ai", "kbot_raw", auth)

    mock_nexus_service_class.assert_called_once_with(host="konverso.ai", auth=auth)


def test_getname_valid_returns_name(nexus_storage: NexusStorage) -> None:
    """get_name returns the storage identifier."""
    assert compare("eq", nexus_storage.get_name(), "nexus")


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        (None, ""),
        ("", ""),
        ("/kbot_raw/folder/file.tar.gz", "folder/file.tar.gz"),
        ("other/file.tar.gz", "other/file.tar.gz"),
    ],
    ids=["none", "empty", "strips_repository", "keeps_foreign_path"],
)
def test_normalizekey_valid_strips_repository_prefix(
    nexus_storage: NexusStorage, path: str | None, expected: str
) -> None:
    """_normalize_key removes the leading slash and repository prefix."""
    assert compare("eq", nexus_storage._normalize_key(path), expected)


@pytest.mark.parametrize(
    ("prefix", "expected"),
    [("", ""), ("folder", "folder/"), ("/folder/", "folder/")],
)
def test_normalizeprefix_valid_appends_trailing_slash(nexus_storage: NexusStorage, prefix: str, expected: str) -> None:
    """_normalize_prefix strips the leading slash and appends a trailing one."""
    assert compare("eq", nexus_storage._normalize_prefix(prefix), expected)


@pytest.mark.parametrize("key", ["test_repo.tar.gz", "/test_repo.tar.gz"])
def test_repositorypath_valid_builds_path(nexus_storage: NexusStorage, key: str) -> None:
    """_repository_path builds the absolute repository path."""
    assert compare("eq", nexus_storage._repository_path(key), "/kbot_raw/test_repo.tar.gz")


@pytest.mark.parametrize("found", [True, False])
def test_exists_valid_returns_service_answer(
    nexus_storage: NexusStorage, mock_nexus_service: NonCallableMagicMock, found: bool
) -> None:
    """exists returns what the service reports."""
    mock_nexus_service.file_exists.return_value = found

    assert compare("is", nexus_storage.exists("test_repo.tar.gz"), found)


def test_exists_valid_queries_repository_path(
    nexus_storage: NexusStorage, mock_nexus_service: NonCallableMagicMock
) -> None:
    """exists asks the service about the repository path."""
    nexus_storage.exists("test_repo.tar.gz")

    mock_nexus_service.file_exists.assert_awaited_once_with("/kbot_raw/test_repo.tar.gz")


def test_get_valid_returns_content(nexus_storage: NexusStorage, mock_nexus_service: NonCallableMagicMock) -> None:
    """get returns the decoded object content."""
    mock_nexus_service.file_exists.return_value = True
    mock_nexus_service.get_file.side_effect = lambda _path, local: Path(local).write_text("hello", encoding="utf-8")

    assert compare("eq", nexus_storage.get("file.txt"), "hello")


def test_get_valid_returns_none_when_missing(
    nexus_storage: NexusStorage, mock_nexus_service: NonCallableMagicMock
) -> None:
    """get returns None when the object does not exist."""
    mock_nexus_service.file_exists.return_value = False

    assert compare("is", nexus_storage.get("missing.txt"), None)


def test_get_valid_returns_none_on_download_error(
    nexus_storage: NexusStorage, mock_nexus_service: NonCallableMagicMock
) -> None:
    """get returns None when download fails."""
    mock_nexus_service.file_exists.return_value = True
    mock_nexus_service.get_file.side_effect = RuntimeError("boom")

    assert compare("is", nexus_storage.get("file.txt"), None)


def test_download_valid_calls_service(
    nexus_storage: NexusStorage, mock_nexus_service: NonCallableMagicMock, tmp_path: Path
) -> None:
    """download delegates to NexusService.download_and_extract."""
    nexus_storage.download("test_repo.tar.gz", str(tmp_path))

    mock_nexus_service.download_and_extract.assert_awaited_once_with("/kbot_raw/test_repo.tar.gz", str(tmp_path))


def test_download_invalid_propagates_http_error(
    nexus_storage: NexusStorage, mock_nexus_service: NonCallableMagicMock, tmp_path: Path
) -> None:
    """download propagates Nexus HTTP errors."""
    mock_nexus_service.download_and_extract.side_effect = NexusHttpError(404, "Not found")

    with pytest.raises(NexusHttpError):
        nexus_storage.download("missing.tar.gz", str(tmp_path))


@pytest.mark.parametrize(
    ("method_name", "args"),
    [
        ("set", ("key", "value")),
        ("delete", ("key",)),
        ("delete_folder", ("key",)),
        ("restore_soft_deleted_blob", ("key",)),
    ],
)
def test_unsupported_invalid_raise_not_implemented(
    nexus_storage: NexusStorage, method_name: str, args: tuple[Any, ...]
) -> None:
    """Unsupported storage operations raise NotImplementedError."""
    with pytest.raises(NotImplementedError):
        getattr(nexus_storage, method_name)(*args)


@pytest.mark.parametrize(
    ("prefix", "paths", "expected"),
    [
        ("", ["/kbot_raw/a.tar.gz", "/kbot_raw/f/b.tar.gz"], ["a.tar.gz", "f/b.tar.gz"]),
        ("folder/", ["/kbot_raw/folder/a", "/kbot_raw/other/b"], ["folder/a"]),
        ("folder", ["/kbot_raw/folder/a", "/kbot_raw/folder2/b"], ["folder/a"]),
    ],
    ids=["no_prefix", "slash_prefix", "bare_prefix"],
)
def test_list_valid_yields_matching_keys(
    nexus_storage: NexusStorage,
    mock_nexus_service: NonCallableMagicMock,
    prefix: str,
    paths: list[str],
    expected: list[str],
) -> None:
    """list yields keys under the requested prefix."""
    mock_nexus_service.list_repository.return_value = [NexusFile(path=p) for p in paths]

    assert compare("eq", list(nexus_storage.list(prefix)), expected)


@pytest.mark.parametrize(
    ("folder", "paths", "expected"),
    [
        (
            "folder/",
            ["/kbot_raw/folder/file.tar.gz", "/kbot_raw/folder/sub/file.tar.gz"],
            ["folder/file.tar.gz"],
        ),
        ("", ["/kbot_raw/a.tar.gz", "/kbot_raw/f/b.tar.gz"], ["a.tar.gz"]),
        ("folder/", ["/kbot_raw/folder/sub/"], ["folder/sub/"]),
    ],
    ids=["skips_nested", "root", "keeps_directory_entry"],
)
def test_listfilesinfolder_valid_yields_direct_children(
    nexus_storage: NexusStorage,
    mock_nexus_service: NonCallableMagicMock,
    folder: str,
    paths: list[str],
    expected: list[str],
) -> None:
    """list_files_in_folder yields only the entries directly inside the folder."""
    mock_nexus_service.list_repository.return_value = [NexusFile(path=p) for p in paths]

    assert compare("eq", list(nexus_storage.list_files_in_folder(folder)), expected)


@pytest.mark.parametrize(
    ("path", "paths", "expected"),
    [
        (
            "releases/",
            ["/kbot_raw/releases/app/f.tar.gz", "/kbot_raw/releases/lib/f.tar.gz"],
            ["app", "lib"],
        ),
        (
            "releases/",
            ["/kbot_raw/releases/readme.txt", "/kbot_raw/releases/app/f.tar.gz"],
            ["app"],
        ),
        (
            "releases/",
            ["/kbot_raw/releases/app/a.tar.gz", "/kbot_raw/releases/app/b.tar.gz"],
            ["app"],
        ),
        ("", ["/kbot_raw/app/a.tar.gz", "/kbot_raw/top.txt"], ["app"]),
    ],
    ids=["direct_children", "skips_files", "deduplicates", "root"],
)
def test_listfolders_valid_yields_direct_children(
    nexus_storage: NexusStorage,
    mock_nexus_service: NonCallableMagicMock,
    path: str,
    paths: list[str],
    expected: list[str],
) -> None:
    """list_folders yields each folder directly inside the path once."""
    mock_nexus_service.list_repository.return_value = [NexusFile(path=p) for p in paths]

    assert compare("eq", list(nexus_storage.list_folders(path)), expected)
