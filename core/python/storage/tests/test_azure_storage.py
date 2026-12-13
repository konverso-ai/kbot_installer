"""Tests for azure_storage module."""

import logging
from types import SimpleNamespace

import pytest
from azure.core.exceptions import ClientAuthenticationError, ResourceNotFoundError
from azure.storage.blob import (
    BlobClient,
    BlobPrefix,
    ContainerClient,
    StorageStreamDownloader,
)
from pytest_mock import MockerFixture

from backend.base import BackendBase
from storage.azure_storage import AzureStorage
from utils.utils_for_unit_tests import compare

NO_CLIENT_MESSAGE = "Container client unavailable"


def test_azurestorage_valid_sets_container_name(azure_storage: AzureStorage) -> None:
    """The constructor stores the container name."""
    assert compare("eq", azure_storage.container_name, "test-container")


def test_azurestorage_valid_sets_backend(azure_storage: AzureStorage, azure_mock_backend: BackendBase) -> None:
    """The constructor stores the backend."""
    assert compare("is", azure_storage._get_backend(), azure_mock_backend)


def test_getname_valid_returns_azure(azure_storage: AzureStorage) -> None:
    """get_name returns the storage identifier."""
    assert compare("eq", azure_storage.get_name(), "azure")


def test_getcontainername_valid_returns_container(azure_storage: AzureStorage) -> None:
    """get_container_name returns the configured container."""
    assert compare("eq", azure_storage.get_container_name(), "test-container")


@pytest.mark.parametrize(
    ("new_name", "expected"),
    [
        pytest.param("  new-container  ", "new-container", id="strips"),
        pytest.param("   ", "test-container", id="blank-ignored"),
        pytest.param("", "test-container", id="empty-ignored"),
    ],
)
def test_setcontainername_valid_updates_container(azure_storage: AzureStorage, new_name: str, expected: str) -> None:
    """set_container_name strips the name and ignores blank values."""
    azure_storage.set_container_name(new_name)
    assert compare("eq", azure_storage.container_name, expected)


def test_getcontainerclient_valid_returns_container_client(
    azure_storage: AzureStorage, azure_mock_container_client: ContainerClient
) -> None:
    """The container client comes from the backend client."""
    assert compare("is", azure_storage._get_container_client(), azure_mock_container_client)


def test_getcontainerclient_valid_returns_none_without_client(
    azure_storage_no_client: AzureStorage,
) -> None:
    """No backend client means no container client."""
    assert compare("is", azure_storage_no_client._get_container_client(), None)


def test_getcontainerclient_valid_requests_configured_container(
    azure_storage: AzureStorage, azure_mock_backend: BackendBase
) -> None:
    """The backend client is asked for the configured container."""
    azure_storage._get_container_client()
    azure_mock_backend.get_client.return_value.get_container_client.assert_called_once_with("test-container")


@pytest.mark.parametrize(
    ("value", "encoding", "expected"),
    [
        pytest.param("hello", "utf-8", b"hello", id="str"),
        pytest.param("é", "latin-1", b"\xe9", id="str-encoding"),
        pytest.param(b"raw", "utf-8", b"raw", id="bytes"),
    ],
)
def test_set_valid_uploads_encoded_content(
    azure_storage: AzureStorage,
    azure_mock_container_client: ContainerClient,
    value: str | bytes,
    encoding: str,
    expected: bytes,
) -> None:
    """set uploads the encoded content, overwriting."""
    azure_storage.set("file.txt", value, encoding)
    azure_mock_container_client.upload_blob.assert_called_once_with(name="file.txt", data=expected, overwrite=True)


def test_set_valid_aborts_without_client(
    azure_storage_no_client: AzureStorage,
    azure_mock_container_client: ContainerClient,
) -> None:
    """set uploads nothing when the container client is unavailable."""
    azure_storage_no_client.set("file.txt", "hello")
    azure_mock_container_client.upload_blob.assert_not_called()


def test_set_valid_logs_upload_failure(
    azure_storage: AzureStorage,
    azure_mock_container_client: ContainerClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """set logs and swallows upload errors."""
    azure_mock_container_client.upload_blob.side_effect = RuntimeError("boom")
    azure_storage.set("file.txt", "hello")
    assert compare("in", "Upload failed for 'file.txt'", caplog.text)


@pytest.mark.parametrize(
    ("data", "encoding", "expected"),
    [
        pytest.param(b"hello", "utf-8", "hello", id="utf8"),
        pytest.param(b"\xe9", "latin-1", "é", id="latin1"),
    ],
)
def test_get_valid_returns_decoded_content(
    azure_storage: AzureStorage,
    azure_mock_downloader: StorageStreamDownloader,
    data: bytes,
    encoding: str,
    expected: str,
) -> None:
    """get returns the blob content decoded."""
    azure_mock_downloader.readall.return_value = data
    assert compare("eq", azure_storage.get("file.txt", encoding), expected)


def test_get_valid_returns_none_on_missing_blob(
    azure_storage: AzureStorage, azure_mock_blob_client: BlobClient
) -> None:
    """get returns None when the blob does not exist."""
    azure_mock_blob_client.download_blob.side_effect = ResourceNotFoundError("missing")
    assert compare("is", azure_storage.get("missing.txt"), None)


def test_get_valid_missing_blob_logs_no_warning(
    azure_storage: AzureStorage,
    azure_mock_blob_client: BlobClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A missing blob is not reported above debug level."""
    azure_mock_blob_client.download_blob.side_effect = ResourceNotFoundError("missing")
    azure_storage.get("missing.txt")
    assert compare("eq", [r for r in caplog.records if r.levelno >= logging.WARNING], [])


def test_get_valid_returns_none_on_error(azure_storage: AzureStorage, azure_mock_blob_client: BlobClient) -> None:
    """get returns None on unexpected errors."""
    azure_mock_blob_client.download_blob.side_effect = RuntimeError("boom")
    assert compare("is", azure_storage.get("file.txt"), None)


def test_get_valid_logs_unexpected_error(
    azure_storage: AzureStorage,
    azure_mock_blob_client: BlobClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """get logs unexpected errors."""
    azure_mock_blob_client.download_blob.side_effect = RuntimeError("boom")
    azure_storage.get("file.txt")
    assert compare("in", "Retrieval failed for key='file.txt'", caplog.text)


def test_get_valid_returns_none_without_client(
    azure_storage_no_client: AzureStorage,
) -> None:
    """get returns None when the container client is unavailable."""
    assert compare("is", azure_storage_no_client.get("file.txt"), None)


def test_download_valid_extracts_archive_into_directory(
    azure_storage: AzureStorage, mocker: MockerFixture, tmp_path
) -> None:
    """download extracts into an existing directory through the tar helper."""
    extract = mocker.patch("storage.azure_storage.download_and_extract_tar_gz", autospec=True)
    azure_storage.download("archive.tar.gz", str(tmp_path))
    extract.assert_called_once_with(azure_storage._download_to, "archive.tar.gz", tmp_path)


def test_download_valid_writes_file(
    azure_storage: AzureStorage,
    azure_mock_downloader: StorageStreamDownloader,
    tmp_path,
) -> None:
    """download writes the blob content into a local file."""
    azure_mock_downloader.readinto.side_effect = lambda stream: stream.write(b"data")
    target = tmp_path / "file.bin"
    azure_storage.download("file.bin", str(target))
    assert compare("eq", target.read_bytes(), b"data")


def test_downloadto_valid_streams_blob_into_stream(
    azure_storage: AzureStorage,
    azure_mock_downloader: StorageStreamDownloader,
    tmp_path,
) -> None:
    """_download_to reads the blob into the given stream."""
    with (tmp_path / "out").open("wb") as stream:
        azure_storage._download_to("file.bin", stream)
        azure_mock_downloader.readinto.assert_called_once_with(stream)


def test_downloadto_valid_aborts_without_client(
    azure_storage_no_client: AzureStorage,
    azure_mock_container_client: ContainerClient,
    tmp_path,
) -> None:
    """_download_to does nothing when the container client is unavailable."""
    with (tmp_path / "out").open("wb") as stream:
        azure_storage_no_client._download_to("file.bin", stream)
    azure_mock_container_client.get_blob_client.assert_not_called()


@pytest.mark.parametrize(
    ("prefix", "expected_prefix"),
    [
        pytest.param("", "", id="empty"),
        pytest.param("folder", "folder/", id="slash-added"),
        pytest.param("folder/", "folder/", id="slash-kept"),
    ],
)
def test_list_valid_normalizes_prefix(
    azure_storage: AzureStorage,
    azure_mock_container_client: ContainerClient,
    prefix: str,
    expected_prefix: str,
) -> None:
    """list queries blobs with a slash-terminated prefix."""
    azure_mock_container_client.list_blobs.return_value = []
    list(azure_storage.list(prefix))
    azure_mock_container_client.list_blobs.assert_called_once_with(name_starts_with=expected_prefix)


def test_list_valid_returns_blob_names(
    azure_storage: AzureStorage, azure_mock_container_client: ContainerClient
) -> None:
    """list yields the blob names."""
    azure_mock_container_client.list_blobs.return_value = [
        SimpleNamespace(name="a/1"),
        SimpleNamespace(name="a/2"),
    ]
    assert compare("eq", list(azure_storage.list("a")), ["a/1", "a/2"])


def test_list_valid_empty_without_client(azure_storage_no_client: AzureStorage) -> None:
    """list yields nothing when the container client is unavailable."""
    assert compare("eq", list(azure_storage_no_client.list("a")), [])


def test_list_valid_empty_on_error(azure_storage: AzureStorage, azure_mock_container_client: ContainerClient) -> None:
    """list yields nothing when listing fails."""
    azure_mock_container_client.list_blobs.side_effect = RuntimeError("boom")
    assert compare("eq", list(azure_storage.list("a")), [])


def test_listfilesinfolder_valid_returns_blob_names(
    azure_storage: AzureStorage, azure_mock_container_client: ContainerClient
) -> None:
    """list_files_in_folder yields the blob names of the folder."""
    azure_mock_container_client.list_blobs.return_value = [SimpleNamespace(name="a/1")]
    assert compare("eq", list(azure_storage.list_files_in_folder("a")), ["a/1"])


def test_listfolders_valid_returns_folder_names(
    azure_storage: AzureStorage, azure_mock_container_client: ContainerClient
) -> None:
    """list_folders yields prefixes relative to the path, skipping blobs and the path itself."""
    azure_mock_container_client.walk_blobs.return_value = [
        BlobPrefix(prefix="root/one/"),
        SimpleNamespace(name="root/file.txt"),
        BlobPrefix(prefix="root/"),
        BlobPrefix(prefix="root/two/"),
    ]
    assert compare("eq", list(azure_storage.list_folders("root")), ["one", "two"])


@pytest.mark.parametrize(
    ("path", "expected_prefix"),
    [
        pytest.param("", "", id="empty"),
        pytest.param("root", "root/", id="slash-added"),
        pytest.param("root/", "root/", id="slash-kept"),
    ],
)
def test_listfolders_valid_normalizes_path(
    azure_storage: AzureStorage,
    azure_mock_container_client: ContainerClient,
    path: str,
    expected_prefix: str,
) -> None:
    """list_folders walks blobs with a slash-terminated prefix."""
    azure_mock_container_client.walk_blobs.return_value = []
    list(azure_storage.list_folders(path))
    azure_mock_container_client.walk_blobs.assert_called_once_with(name_starts_with=expected_prefix, delimiter="/")


def test_listfolders_valid_empty_without_client(
    azure_storage_no_client: AzureStorage,
) -> None:
    """list_folders yields nothing when the container client is unavailable."""
    assert compare("eq", list(azure_storage_no_client.list_folders("root")), [])


def test_listfolders_valid_empty_on_error(
    azure_storage: AzureStorage, azure_mock_container_client: ContainerClient
) -> None:
    """list_folders yields nothing when walking fails."""
    azure_mock_container_client.walk_blobs.side_effect = RuntimeError("boom")
    assert compare("eq", list(azure_storage.list_folders("root")), [])


def test_delete_valid_deletes_blob(azure_storage: AzureStorage, azure_mock_container_client: ContainerClient) -> None:
    """delete removes the blob."""
    azure_storage.delete("file.txt")
    azure_mock_container_client.delete_blob.assert_called_once_with("file.txt")


def test_delete_valid_aborts_without_client(
    azure_storage_no_client: AzureStorage,
    azure_mock_container_client: ContainerClient,
) -> None:
    """delete does nothing when the container client is unavailable."""
    azure_storage_no_client.delete("file.txt")
    azure_mock_container_client.delete_blob.assert_not_called()


def test_delete_valid_logs_failure(
    azure_storage: AzureStorage,
    azure_mock_container_client: ContainerClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """delete logs and swallows errors."""
    azure_mock_container_client.delete_blob.side_effect = RuntimeError("boom")
    azure_storage.delete("file.txt")
    assert compare("in", "Deletion failed for key='file.txt'", caplog.text)


def test_deletefolder_valid_deletes_single_chunk(
    azure_storage: AzureStorage, azure_mock_container_client: ContainerClient
) -> None:
    """delete_folder deletes the blobs of a small folder in one call."""
    azure_mock_container_client.list_blobs.return_value = [
        SimpleNamespace(name="a/1"),
        SimpleNamespace(name="a/2"),
    ]
    azure_storage.delete_folder("a/")
    azure_mock_container_client.delete_blobs.assert_called_once_with("a/1", "a/2")


def test_deletefolder_valid_chunks_by_twenty(
    azure_storage: AzureStorage, azure_mock_container_client: ContainerClient
) -> None:
    """delete_folder deletes blobs 20 at a time."""
    azure_mock_container_client.list_blobs.return_value = [SimpleNamespace(name=f"a/{i}") for i in range(25)]
    azure_storage.delete_folder("a/")
    assert compare(
        "eq",
        [len(call.args) for call in azure_mock_container_client.delete_blobs.call_args_list],
        [20, 5],
    )


def test_deletefolder_valid_skips_empty_folder(
    azure_storage: AzureStorage, azure_mock_container_client: ContainerClient
) -> None:
    """delete_folder deletes nothing when no blob matches."""
    azure_mock_container_client.list_blobs.return_value = []
    azure_storage.delete_folder("a/")
    azure_mock_container_client.delete_blobs.assert_not_called()


def test_deletefolder_valid_aborts_without_client(
    azure_storage_no_client: AzureStorage,
    azure_mock_container_client: ContainerClient,
) -> None:
    """delete_folder does nothing when the container client is unavailable."""
    azure_storage_no_client.delete_folder("a/")
    azure_mock_container_client.list_blobs.assert_not_called()


def test_restoresoftdeletedblob_valid_false_without_client(
    azure_storage_no_client: AzureStorage,
) -> None:
    """restore returns False when the container client is unavailable."""
    assert compare("is", azure_storage_no_client.restore_soft_deleted_blob("a"), False)


def test_restoresoftdeletedblob_valid_false_without_blob_client(
    azure_storage: AzureStorage, azure_mock_container_client: ContainerClient
) -> None:
    """restore returns False when the blob client cannot be built."""
    azure_mock_container_client.get_blob_client.side_effect = RuntimeError("boom")
    assert compare("is", azure_storage.restore_soft_deleted_blob("a"), False)


@pytest.mark.parametrize(
    ("properties", "undelete_error", "expected"),
    [
        pytest.param([SimpleNamespace(deleted=False)], None, True, id="not-deleted"),
        pytest.param([RuntimeError("boom")], None, False, id="properties-error"),
        pytest.param(
            [SimpleNamespace(deleted=True), SimpleNamespace(deleted=False)],
            None,
            True,
            id="restored",
        ),
        pytest.param(
            [SimpleNamespace(deleted=True), SimpleNamespace(deleted=True)],
            None,
            False,
            id="still-deleted",
        ),
        pytest.param(
            [SimpleNamespace(deleted=True)],
            ResourceNotFoundError("gone"),
            False,
            id="not-found",
        ),
        pytest.param(
            [SimpleNamespace(deleted=True)],
            RuntimeError("boom"),
            False,
            id="undelete-error",
        ),
    ],
)
def test_restoresoftdeletedblob_valid_returns_restore_outcome(
    azure_storage: AzureStorage,
    azure_mock_blob_client: BlobClient,
    properties: list,
    undelete_error: Exception | None,
    expected: bool,
) -> None:
    """restore reports whether the blob ends up not deleted."""
    azure_mock_blob_client.get_blob_properties.side_effect = properties
    azure_mock_blob_client.undelete_blob.side_effect = undelete_error
    assert compare("is", azure_storage.restore_soft_deleted_blob("a"), expected)


def test_checkauthorization_valid_uploads_probe_blob(
    azure_storage: AzureStorage, azure_mock_container_client: ContainerClient
) -> None:
    """check_authorization uploads a probe blob with the given limits."""
    azure_storage.check_authorization(timeout=7, connection_timeout=3, retry_total=1)
    azure_mock_container_client.upload_blob.assert_called_once_with(
        name="temp_blob_for_checking",
        data=b"Hi",
        overwrite=True,
        timeout=7,
        connection_timeout=3,
        retry_total=1,
    )


def test_checkauthorization_valid_deletes_probe_blob(
    azure_storage: AzureStorage, azure_mock_container_client: ContainerClient
) -> None:
    """check_authorization deletes the probe blob."""
    azure_storage.check_authorization()
    azure_mock_container_client.delete_blob.assert_called_once_with(
        "temp_blob_for_checking", timeout=10, connection_timeout=5, retry_total=0
    )


def test_checkauthorization_invalid_without_client(
    azure_storage_no_client: AzureStorage,
) -> None:
    """check_authorization raises when the container client is unavailable."""
    with pytest.raises(RuntimeError, match="Authentication failed"):
        azure_storage_no_client.check_authorization()


@pytest.mark.parametrize(
    ("error", "message"),
    [
        pytest.param(
            ClientAuthenticationError("denied"),
            "Authentication failed. Ensure the SAS token and",
            id="authentication",
        ),
        pytest.param(
            RuntimeError("boom"),
            "Unexpected error during authorization check",
            id="unexpected",
        ),
    ],
)
def test_checkauthorization_invalid_wraps_upload_errors(
    azure_storage: AzureStorage,
    azure_mock_container_client: ContainerClient,
    error: Exception,
    message: str,
) -> None:
    """check_authorization wraps upload errors in RuntimeError."""
    azure_mock_container_client.upload_blob.side_effect = error
    with pytest.raises(RuntimeError, match=message):
        azure_storage.check_authorization()
