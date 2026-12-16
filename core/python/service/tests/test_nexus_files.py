"""Tests for service.nexus_files module."""

import pytest
from service.nexus_files import NexusFiles
from utils.utils_for_unit_tests import compare


def _paths(files: NexusFiles) -> list[str]:
    return [item.path for item in files]


def test_fromjson_valid_builds_files(mock_service) -> None:
    """It builds one NexusFile per item."""
    files = NexusFiles.from_json({"items": [{"path": "/a"}, {"path": "/b"}]}, service=mock_service)

    assert compare("eq", _paths(files), ["/a", "/b"])


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        pytest.param({"continuationToken": "tok-1"}, "tok-1", id="token"),
        pytest.param({}, None, id="no-token"),
    ],
)
def test_fromjson_valid_keeps_continuation_token(mock_service, data, expected) -> None:
    """It keeps the continuation token of the payload."""
    files = NexusFiles.from_json(data, service=mock_service)

    assert compare("eq", files.continuation_token, expected)


def test_fromjson_valid_handles_missing_items(mock_service) -> None:
    """It builds an empty collection when items are absent."""
    files = NexusFiles.from_json({}, service=mock_service)

    assert compare("eq", len(files), 0)


def test_fromjson_valid_binds_service(mock_service) -> None:
    """It binds the service to the collection."""
    files = NexusFiles.from_json({}, service=mock_service)

    assert compare("is", files._service, mock_service)  # noqa: SLF001


def test_empty_valid_returns_no_files(mock_service) -> None:
    """It returns a collection without files."""
    assert compare("eq", len(NexusFiles.empty(service=mock_service)), 0)


def test_empty_valid_binds_service(mock_service) -> None:
    """It binds the service to the empty collection."""
    files = NexusFiles.empty(service=mock_service)

    assert compare("is", files._service, mock_service)  # noqa: SLF001


def test_extendfromjson_valid_appends_files(mock_service) -> None:
    """It appends the files of the page."""
    files = NexusFiles.empty(service=mock_service)

    files.extend_from_json({"items": [{"path": "/a"}], "continuationToken": "t"})

    assert compare("eq", _paths(files), ["/a"])


@pytest.mark.parametrize(
    ("page", "expected"),
    [
        pytest.param({"continuationToken": "t2"}, "t2", id="token"),
        pytest.param({}, None, id="no-token"),
    ],
)
def test_extendfromjson_valid_replaces_continuation_token(mock_service, page, expected) -> None:
    """It replaces the continuation token with the page's one."""
    files = NexusFiles.empty(service=mock_service)

    files.extend_from_json(page)

    assert compare("eq", files.continuation_token, expected)


def test_extendfromjson_invalid_without_service_raises() -> None:
    """It raises RuntimeError when the collection has no bound service."""
    with pytest.raises(RuntimeError):
        NexusFiles().extend_from_json({})


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        pytest.param({}, ["/a/b/x.txt", "/a/b/y.zip", "/a/c/z.txt", "w.txt"], id="no-filter"),
        pytest.param({"folder_name": "a/b"}, ["/a/b/x.txt", "/a/b/y.zip"], id="folder-name"),
        pytest.param({"folder_starts_with": "a/"}, ["/a/b/x.txt", "/a/b/y.zip", "/a/c/z.txt"], id="folder-prefix"),
        pytest.param({"name": "z.txt"}, ["/a/c/z.txt"], id="name"),
        pytest.param({"ends_with": ".txt"}, ["/a/b/x.txt", "/a/c/z.txt", "w.txt"], id="ends-with"),
        pytest.param({"not_ends_with": ".txt"}, ["/a/b/y.zip"], id="not-ends-with"),
        pytest.param({"contains": "/c/"}, ["/a/c/z.txt"], id="contains"),
        pytest.param({"folder_name": "a/b", "ends_with": ".zip"}, ["/a/b/y.zip"], id="combined"),
    ],
)
def test_filter_valid_selects_matching_files(stub_files, kwargs, expected) -> None:
    """It keeps only the files matching every given criterion."""
    assert compare("eq", _paths(stub_files.filter(**kwargs)), expected)


def test_filter_valid_keeps_bound_service(stub_files, mock_service) -> None:
    """It binds the filtered collection to the same service."""
    assert compare("is", stub_files.filter(name="x.txt")._service, mock_service)  # noqa: SLF001


def test_latest_valid_returns_most_recently_modified(stub_files) -> None:
    """It returns the file with the greatest lastModified."""
    assert compare("eq", stub_files.latest().path, "/a/b/y.zip")


def test_latest_valid_empty_returns_none(mock_service) -> None:
    """It returns None when the collection is empty."""
    assert compare("is", NexusFiles.empty(service=mock_service).latest(), None)


def test_iter_valid_yields_files_in_order(stub_files) -> None:
    """It iterates over the files in insertion order."""
    assert compare("eq", [item.path for item in iter(stub_files)], ["/a/b/x.txt", "/a/b/y.zip", "/a/c/z.txt", "w.txt"])


def test_len_valid_counts_files(stub_files) -> None:
    """It returns the number of files."""
    assert compare("eq", len(stub_files), 4)
