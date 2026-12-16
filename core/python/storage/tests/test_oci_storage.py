"""Tests for oci_storage module."""

import logging
from io import BytesIO
from types import SimpleNamespace

import pytest
from oci.exceptions import ServiceError
from oci.object_storage import ObjectStorageClient
from pytest_mock import MockerFixture

from backend.oci_storage_backend import OciStorageBackend
from storage.oci_storage import OciStorage
from utils.utils_for_unit_tests import compare


def make_page(names: list[str], next_start: str | None = None) -> SimpleNamespace:
    """Build a canned ``list_objects`` response."""
    return SimpleNamespace(
        data=SimpleNamespace(
            objects=[SimpleNamespace(name=name) for name in names],
            next_start_with=next_start,
        )
    )


def make_service_error(status: int) -> ServiceError:
    """Build an OCI ``ServiceError`` with the given HTTP status."""
    return ServiceError(status, "code", {}, "message")


def test_ocistorage_valid_sets_bucket_name(oci_storage: OciStorage) -> None:
    """The constructor stores the bucket name."""
    assert compare("eq", oci_storage.bucket_name, "test-bucket")


def test_ocistorage_valid_sets_namespace_name(oci_storage: OciStorage) -> None:
    """The constructor stores the namespace name."""
    assert compare("eq", oci_storage.namespace_name, "test-namespace")


def test_ocistorage_valid_sets_backend(oci_storage: OciStorage, oci_mock_backend: OciStorageBackend) -> None:
    """The constructor stores the backend."""
    assert compare("is", oci_storage._get_backend(), oci_mock_backend)


def test_getname_valid_returns_oci(oci_storage: OciStorage) -> None:
    """get_name returns the storage identifier."""
    assert compare("eq", oci_storage.get_name(), "oci")


def test_getbucketname_valid_returns_bucket(oci_storage: OciStorage) -> None:
    """get_bucket_name returns the configured bucket."""
    assert compare("eq", oci_storage.get_bucket_name(), "test-bucket")


@pytest.mark.parametrize(
    ("new_name", "expected"),
    [
        pytest.param("  new-bucket  ", "new-bucket", id="strips"),
        pytest.param("   ", "test-bucket", id="blank-ignored"),
        pytest.param("", "test-bucket", id="empty-ignored"),
    ],
)
def test_setbucketname_valid_updates_bucket(oci_storage: OciStorage, new_name: str, expected: str) -> None:
    """set_bucket_name strips the name and ignores blank values."""
    oci_storage.set_bucket_name(new_name)
    assert compare("eq", oci_storage.bucket_name, expected)


def test_getclient_valid_returns_backend_client(oci_storage: OciStorage, oci_mock_client: ObjectStorageClient) -> None:
    """The client comes from the backend."""
    assert compare("is", oci_storage._get_client(), oci_mock_client)


@pytest.mark.parametrize(
    ("value", "encoding", "expected"),
    [
        pytest.param("hello", "utf-8", b"hello", id="str"),
        pytest.param("é", "latin-1", b"\xe9", id="str-encoding"),
        pytest.param(b"raw", "utf-8", b"raw", id="bytes"),
    ],
)
def test_set_valid_uploads_encoded_content(
    oci_storage: OciStorage,
    oci_mock_client: ObjectStorageClient,
    value: str | bytes,
    encoding: str,
    expected: bytes,
) -> None:
    """set uploads the encoded content."""
    oci_storage.set("file.txt", value, encoding)
    oci_mock_client.put_object.assert_called_once_with("test-namespace", "test-bucket", "file.txt", expected)


def test_set_valid_aborts_without_client(
    oci_storage_no_client: OciStorage, oci_mock_client: ObjectStorageClient
) -> None:
    """set uploads nothing when the client is unavailable."""
    oci_storage_no_client.set("file.txt", "hello")
    oci_mock_client.put_object.assert_not_called()


def test_set_valid_logs_upload_failure(
    oci_storage: OciStorage,
    oci_mock_client: ObjectStorageClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """set logs and swallows upload errors."""
    oci_mock_client.put_object.side_effect = RuntimeError("boom")
    oci_storage.set("file.txt", "hello")
    assert compare("in", "Upload failed for 'file.txt'", caplog.text)


@pytest.mark.parametrize(
    ("data", "encoding", "expected"),
    [
        pytest.param(b"hello", "utf-8", "hello", id="utf8"),
        pytest.param(b"\xe9", "latin-1", "é", id="latin1"),
    ],
)
def test_get_valid_returns_decoded_content(
    oci_storage: OciStorage,
    oci_mock_client: ObjectStorageClient,
    data: bytes,
    encoding: str,
    expected: str,
) -> None:
    """get returns the object content decoded."""
    oci_mock_client.get_object.return_value = SimpleNamespace(data=SimpleNamespace(content=data))
    assert compare("eq", oci_storage.get("file.txt", encoding), expected)


@pytest.mark.parametrize(
    "error",
    [
        pytest.param(make_service_error(404), id="not-found"),
        pytest.param(make_service_error(500), id="service-error"),
        pytest.param(RuntimeError("boom"), id="unexpected"),
    ],
)
def test_get_valid_returns_none_on_error(
    oci_storage: OciStorage, oci_mock_client: ObjectStorageClient, error: Exception
) -> None:
    """get returns None when the retrieval fails."""
    oci_mock_client.get_object.side_effect = error
    assert compare("is", oci_storage.get("file.txt"), None)


def test_get_valid_missing_object_logs_no_warning(
    oci_storage: OciStorage,
    oci_mock_client: ObjectStorageClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A missing object is not reported above debug level."""
    oci_mock_client.get_object.side_effect = make_service_error(404)
    oci_storage.get("missing.txt")
    assert compare("eq", [r for r in caplog.records if r.levelno >= logging.WARNING], [])


@pytest.mark.parametrize(
    "error",
    [
        pytest.param(make_service_error(500), id="service-error"),
        pytest.param(RuntimeError("boom"), id="unexpected"),
    ],
)
def test_get_valid_logs_retrieval_failure(
    oci_storage: OciStorage,
    oci_mock_client: ObjectStorageClient,
    caplog: pytest.LogCaptureFixture,
    error: Exception,
) -> None:
    """get logs service and unexpected errors."""
    oci_mock_client.get_object.side_effect = error
    oci_storage.get("file.txt")
    assert compare("in", "Retrieval failed for key='file.txt'", caplog.text)


def test_get_valid_returns_none_without_client(
    oci_storage_no_client: OciStorage,
) -> None:
    """get returns None when the client is unavailable."""
    assert compare("is", oci_storage_no_client.get("file.txt"), None)


def test_download_valid_extracts_archive_into_directory(
    oci_storage: OciStorage, mocker: MockerFixture, tmp_path
) -> None:
    """download extracts into an existing directory through the tar helper."""
    extract = mocker.patch("storage.oci_storage.download_and_extract_tar_gz", autospec=True)
    oci_storage.download("archive.tar.gz", str(tmp_path))
    extract.assert_called_once_with(oci_storage._download_to, "archive.tar.gz", tmp_path)


def test_download_valid_writes_file(oci_storage: OciStorage, oci_mock_client: ObjectStorageClient, tmp_path) -> None:
    """download writes the object content into a local file."""
    oci_mock_client.get_object.return_value = SimpleNamespace(
        data=SimpleNamespace(raw=SimpleNamespace(stream=lambda _size, decode_content: [b"da", b"ta"]))
    )
    target = tmp_path / "file.bin"
    oci_storage.download("file.bin", str(target))
    assert compare("eq", target.read_bytes(), b"data")


def test_downloadto_valid_streams_object_chunks(oci_storage: OciStorage, oci_mock_client: ObjectStorageClient) -> None:
    """_download_to writes the streamed chunks into the stream."""
    oci_mock_client.get_object.return_value = SimpleNamespace(
        data=SimpleNamespace(raw=SimpleNamespace(stream=lambda _size, decode_content: [b"a", b"b"]))
    )
    stream = BytesIO()
    oci_storage._download_to("file.bin", stream)
    assert compare("eq", stream.getvalue(), b"ab")


def test_downloadto_valid_aborts_without_client(
    oci_storage_no_client: OciStorage, oci_mock_client: ObjectStorageClient
) -> None:
    """_download_to does nothing when the client is unavailable."""
    oci_storage_no_client._download_to("file.bin", BytesIO())
    oci_mock_client.get_object.assert_not_called()


def test_delete_valid_deletes_object(oci_storage: OciStorage, oci_mock_client: ObjectStorageClient) -> None:
    """delete removes the object."""
    oci_storage.delete("file.txt")
    oci_mock_client.delete_object.assert_called_once_with("test-namespace", "test-bucket", "file.txt")


def test_delete_valid_aborts_without_client(
    oci_storage_no_client: OciStorage, oci_mock_client: ObjectStorageClient
) -> None:
    """delete does nothing when the client is unavailable."""
    oci_storage_no_client.delete("file.txt")
    oci_mock_client.delete_object.assert_not_called()


def test_delete_valid_logs_failure(
    oci_storage: OciStorage,
    oci_mock_client: ObjectStorageClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """delete logs and swallows errors."""
    oci_mock_client.delete_object.side_effect = RuntimeError("boom")
    oci_storage.delete("file.txt")
    assert compare("in", "Deletion failed for key='file.txt'", caplog.text)


def test_deletefolder_valid_deletes_listed_objects(
    oci_storage: OciStorage, oci_mock_client: ObjectStorageClient
) -> None:
    """delete_folder deletes every object under the prefix."""
    oci_mock_client.list_objects.return_value = make_page(["a/1"])
    oci_storage.delete_folder("a")
    oci_mock_client.delete_object.assert_called_once_with("test-namespace", "test-bucket", "a/1")


@pytest.mark.parametrize(
    ("key", "expected_prefix"),
    [
        pytest.param("", "", id="empty"),
        pytest.param("a", "a/", id="slash-added"),
        pytest.param("a/", "a/", id="slash-kept"),
    ],
)
def test_deletefolder_valid_normalizes_prefix(
    oci_storage: OciStorage,
    oci_mock_client: ObjectStorageClient,
    key: str,
    expected_prefix: str,
) -> None:
    """delete_folder lists objects with a slash-terminated prefix."""
    oci_mock_client.list_objects.return_value = make_page([])
    oci_storage.delete_folder(key)
    oci_mock_client.list_objects.assert_called_once_with(
        "test-namespace", "test-bucket", prefix=expected_prefix, start=None, fields="name"
    )


def test_deletefolder_valid_skips_empty_folder(oci_storage: OciStorage, oci_mock_client: ObjectStorageClient) -> None:
    """delete_folder deletes nothing when no object matches."""
    oci_mock_client.list_objects.return_value = make_page([])
    oci_storage.delete_folder("a/")
    oci_mock_client.delete_object.assert_not_called()


def test_deletefolder_valid_aborts_without_client(
    oci_storage_no_client: OciStorage, oci_mock_client: ObjectStorageClient
) -> None:
    """delete_folder does nothing when the client is unavailable."""
    oci_storage_no_client.delete_folder("a/")
    oci_mock_client.list_objects.assert_not_called()


def test_deletefolder_valid_logs_failure(
    oci_storage: OciStorage,
    oci_mock_client: ObjectStorageClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """delete_folder logs and swallows errors."""
    oci_mock_client.list_objects.return_value = make_page(["a/1"])
    oci_mock_client.delete_object.side_effect = RuntimeError("boom")
    oci_storage.delete_folder("a/")
    assert compare("in", "Failed to delete folder 'a/'", caplog.text)


def test_list_valid_returns_object_names_across_pages(
    oci_storage: OciStorage, oci_mock_client: ObjectStorageClient
) -> None:
    """list follows pagination and yields every object name."""
    oci_mock_client.list_objects.side_effect = [
        make_page(["a/1", "a/2"], next_start="a/3"),
        make_page(["a/3"]),
    ]
    assert compare("eq", list(oci_storage.list("a/")), ["a/1", "a/2", "a/3"])


def test_list_valid_requests_next_page_from_cursor(
    oci_storage: OciStorage, oci_mock_client: ObjectStorageClient
) -> None:
    """list passes the previous page cursor as ``start``."""
    oci_mock_client.list_objects.side_effect = [
        make_page(["a/1"], next_start="a/2"),
        make_page([]),
    ]
    list(oci_storage.list("a/"))
    oci_mock_client.list_objects.assert_called_with(
        "test-namespace", "test-bucket", prefix="a/", start="a/2", fields="name"
    )


def test_list_valid_empty_without_client(oci_storage_no_client: OciStorage) -> None:
    """list yields nothing when the client is unavailable."""
    assert compare("eq", list(oci_storage_no_client.list("a/")), [])


def test_list_valid_empty_on_error(oci_storage: OciStorage, oci_mock_client: ObjectStorageClient) -> None:
    """list yields nothing when listing fails."""
    oci_mock_client.list_objects.side_effect = RuntimeError("boom")
    assert compare("eq", list(oci_storage.list("a/")), [])


def test_listfilesinfolder_valid_returns_object_names(
    oci_storage: OciStorage, oci_mock_client: ObjectStorageClient
) -> None:
    """list_files_in_folder yields the object names of the folder."""
    oci_mock_client.list_objects.return_value = make_page(["a/1"])
    assert compare("eq", list(oci_storage.list_files_in_folder("a/")), ["a/1"])


@pytest.mark.parametrize(
    ("prefixes", "expected"),
    [
        pytest.param(["root/one/", "root/two/"], ["one", "two"], id="relative-names"),
        pytest.param(["root/", "root/one/"], ["one"], id="skips-path-itself"),
        pytest.param(None, [], id="no-prefixes"),
    ],
)
def test_listfolders_valid_returns_folder_names(
    oci_storage: OciStorage,
    oci_mock_client: ObjectStorageClient,
    prefixes: list[str] | None,
    expected: list[str],
) -> None:
    """list_folders yields prefixes relative to the path."""
    oci_mock_client.list_objects.return_value = SimpleNamespace(data=SimpleNamespace(prefixes=prefixes))
    assert compare("eq", list(oci_storage.list_folders("root/")), expected)


def test_listfolders_valid_empty_without_client(
    oci_storage_no_client: OciStorage,
) -> None:
    """list_folders yields nothing when the client is unavailable."""
    assert compare("eq", list(oci_storage_no_client.list_folders("root/")), [])


def test_listfolders_valid_empty_on_error(oci_storage: OciStorage, oci_mock_client: ObjectStorageClient) -> None:
    """list_folders yields nothing when listing fails."""
    oci_mock_client.list_objects.side_effect = RuntimeError("boom")
    assert compare("eq", list(oci_storage.list_folders("root/")), [])


def test_restoresoftdeletedblob_invalid_not_supported(oci_storage: OciStorage) -> None:
    """OCI has no soft delete."""
    with pytest.raises(NotImplementedError):
        oci_storage.restore_soft_deleted_blob("a")


def test_checkauthorization_valid_uploads_probe_object(
    oci_storage: OciStorage, oci_mock_client: ObjectStorageClient
) -> None:
    """check_authorization uploads a probe object."""
    oci_storage.check_authorization()
    oci_mock_client.put_object.assert_called_once_with("test-namespace", "test-bucket", "temp_blob_for_checking", b"Hi")


def test_checkauthorization_valid_deletes_probe_object(
    oci_storage: OciStorage, oci_mock_client: ObjectStorageClient
) -> None:
    """check_authorization deletes the probe object."""
    oci_storage.check_authorization()
    oci_mock_client.delete_object.assert_called_once_with("test-namespace", "test-bucket", "temp_blob_for_checking")


def test_checkauthorization_invalid_without_client(
    oci_storage_no_client: OciStorage,
) -> None:
    """check_authorization raises when the client is unavailable."""
    with pytest.raises(RuntimeError, match="Authentication failed"):
        oci_storage_no_client.check_authorization()


@pytest.mark.parametrize(
    ("error", "message"),
    [
        pytest.param(make_service_error(401), "Authentication failed. Ensure", id="unauthorized"),
        pytest.param(make_service_error(403), "Authentication failed. Ensure", id="forbidden"),
        pytest.param(
            make_service_error(500),
            "Unexpected error during authorization check",
            id="service-error",
        ),
        pytest.param(
            RuntimeError("boom"),
            "Unexpected error during authorization check",
            id="unexpected",
        ),
    ],
)
def test_checkauthorization_invalid_wraps_upload_errors(
    oci_storage: OciStorage,
    oci_mock_client: ObjectStorageClient,
    error: Exception,
    message: str,
) -> None:
    """check_authorization wraps upload errors in RuntimeError."""
    oci_mock_client.put_object.side_effect = error
    with pytest.raises(RuntimeError, match=message):
        oci_storage.check_authorization()
