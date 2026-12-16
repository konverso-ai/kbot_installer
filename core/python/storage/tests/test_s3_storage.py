"""Tests for s3_storage module."""

import logging
from io import BytesIO
from pathlib import Path
from unittest.mock import NonCallableMagicMock

import pytest
from botocore.exceptions import ClientError, NoCredentialsError
from pytest_mock import MockerFixture

from storage.s3_storage import S3Storage
from utils.utils_for_unit_tests import compare


def _client_error(code: str, operation: str = "GetObject") -> ClientError:
    return ClientError({"Error": {"Code": code, "Message": "msg"}}, operation)


def test_s3storage_valid_sets_attributes(mock_s3_backend: NonCallableMagicMock) -> None:
    """Constructor stores backend, bucket and cluster."""
    instance = S3Storage(backend=mock_s3_backend, bucket_name="my-bucket", cluster_name="cluster")

    assert compare(
        "eq",
        (instance.bucket_name, instance.cluster_name, instance._backend),
        ("my-bucket", "cluster", mock_s3_backend),
    )


def test_get_name_valid_returns_name(s3_storage: S3Storage) -> None:
    """get_name returns the storage identifier."""
    assert compare("eq", s3_storage.get_name(), "s3")


def test_get_bucket_name_valid_returns_bucket(s3_storage: S3Storage) -> None:
    """get_bucket_name returns the configured bucket."""
    assert compare("eq", s3_storage.get_bucket_name(), "test-bucket")


@pytest.mark.parametrize(
    ("new_name", "expected"),
    [("  new-bucket  ", "new-bucket"), ("   ", "test-bucket")],
    ids=["strips_whitespace", "ignores_blank"],
)
def test_set_bucket_name_valid_updates_bucket(s3_storage: S3Storage, new_name: str, expected: str) -> None:
    """set_bucket_name strips the name and ignores blank values."""
    s3_storage.set_bucket_name(new_name)
    assert compare("eq", s3_storage.bucket_name, expected)


@pytest.mark.parametrize(
    ("key", "cluster_name", "expected"),
    [("file.txt", None, "file.txt"), ("file.txt", "cluster", "cluster/file.txt")],
)
def test_prefixedkey_valid_builds_key(
    mock_s3_backend: NonCallableMagicMock,
    key: str,
    cluster_name: str | None,
    expected: str,
) -> None:
    """_prefixed_key applies the cluster prefix when configured."""
    instance = S3Storage(mock_s3_backend, "bucket", cluster_name=cluster_name)
    assert compare("eq", instance._prefixed_key(key), expected)


@pytest.mark.parametrize(
    ("prefix", "cluster_name", "expected"),
    [
        ("", None, ""),
        ("folder", None, "folder/"),
        ("folder/", None, "folder/"),
        ("", "cluster", "cluster/"),
        ("folder", "cluster", "cluster/folder/"),
    ],
)
def test_storageprefix_valid_builds_prefix(
    mock_s3_backend: NonCallableMagicMock,
    prefix: str,
    cluster_name: str | None,
    expected: str,
) -> None:
    """_storage_prefix normalizes list prefixes."""
    instance = S3Storage(mock_s3_backend, "bucket", cluster_name=cluster_name)
    assert compare("eq", instance._storage_prefix(prefix), expected)


def test_gets3client_valid_returns_backend_client(s3_storage: S3Storage, mock_s3_client: NonCallableMagicMock) -> None:
    """_get_s3_client returns the client of the backend."""
    assert compare("is", s3_storage._get_s3_client(), mock_s3_client)


@pytest.mark.parametrize(
    ("value", "expected"),
    [("hello", b"hello"), (b"\x00\x01", b"\x00\x01")],
    ids=["string_encoded", "bytes_untouched"],
)
def test_set_valid_uploads_content(
    s3_storage: S3Storage,
    mock_s3_client: NonCallableMagicMock,
    value: str | bytes,
    expected: bytes,
) -> None:
    """set uploads encoded strings and raw bytes."""
    s3_storage.set("file.txt", value)

    mock_s3_client.put_object.assert_called_once_with(Bucket="test-bucket", Key="file.txt", Body=expected)


def test_set_valid_aborts_without_client(s3_storage_no_client: S3Storage, mock_s3_client: NonCallableMagicMock) -> None:
    """set uploads nothing when the S3 client is unavailable."""
    s3_storage_no_client.set("file.txt", "hello")
    mock_s3_client.put_object.assert_not_called()


def test_set_valid_swallows_upload_errors(s3_storage: S3Storage, mock_s3_client: NonCallableMagicMock) -> None:
    """set logs and swallows upload failures."""
    mock_s3_client.put_object.side_effect = RuntimeError("boom")
    s3_storage.set("file.txt", "hello")
    mock_s3_client.put_object.assert_called_once()


def test_get_valid_returns_decoded_content(s3_storage: S3Storage, mock_s3_client: NonCallableMagicMock) -> None:
    """get returns decoded object content."""
    mock_s3_client.get_object.return_value = {"Body": BytesIO(b"hello")}

    assert compare("eq", s3_storage.get("file.txt"), "hello")


def test_get_valid_returns_none_without_client(s3_storage_no_client: S3Storage) -> None:
    """get returns None when the S3 client is unavailable."""
    assert compare("is", s3_storage_no_client.get("file.txt"), None)


@pytest.mark.parametrize(
    "error",
    [
        _client_error("NoSuchKey"),
        _client_error("500"),
        RuntimeError("boom"),
    ],
    ids=["no_such_key", "other_client_error", "generic_error"],
)
def test_get_valid_returns_none_on_error(
    s3_storage: S3Storage, mock_s3_client: NonCallableMagicMock, error: Exception
) -> None:
    """get returns None on retrieval errors."""
    mock_s3_client.get_object.side_effect = error

    assert compare("is", s3_storage.get("file.txt"), None)


def test_get_valid_stays_quiet_on_nosuchkey(
    s3_storage: S3Storage,
    mock_s3_client: NonCallableMagicMock,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """get logs nothing at warning level when the object does not exist."""
    mock_s3_client.get_object.side_effect = _client_error("NoSuchKey")
    s3_storage.get("missing.txt")

    assert compare("eq", [r for r in caplog.records if r.levelno >= logging.WARNING], [])


def test_download_valid_writes_file(
    s3_storage: S3Storage, mock_s3_client: NonCallableMagicMock, tmp_path: Path
) -> None:
    """download writes object content to a local file."""
    mock_s3_client.download_fileobj.side_effect = lambda _b, _k, stream: stream.write(b"payload")
    local_path = tmp_path / "file.bin"
    s3_storage.download("file.bin", str(local_path))

    assert compare("eq", local_path.read_bytes(), b"payload")


def test_download_valid_extracts_archive_into_directory(
    s3_storage: S3Storage, mocker: MockerFixture, tmp_path: Path
) -> None:
    """download extracts a tar.gz archive when the target is a directory."""
    mock_extract = mocker.patch("storage.s3_storage.download_and_extract_tar_gz", autospec=True)
    s3_storage.download("archive.tar.gz", str(tmp_path))

    mock_extract.assert_called_once_with(s3_storage._download_to, "archive.tar.gz", tmp_path)


def test_downloadto_valid_streams_object(s3_storage: S3Storage, mock_s3_client: NonCallableMagicMock) -> None:
    """_download_to streams the prefixed key of the bucket into the stream."""
    s3_storage.cluster_name = "cluster"
    stream = BytesIO()
    s3_storage._download_to("file.bin", stream)

    mock_s3_client.download_fileobj.assert_called_once_with("test-bucket", "cluster/file.bin", stream)


def test_downloadto_valid_aborts_without_client(
    s3_storage_no_client: S3Storage, mock_s3_client: NonCallableMagicMock
) -> None:
    """_download_to downloads nothing when the S3 client is unavailable."""
    s3_storage_no_client._download_to("file.bin", BytesIO())
    mock_s3_client.download_fileobj.assert_not_called()


def test_delete_valid_calls_delete_object(s3_storage: S3Storage, mock_s3_client: NonCallableMagicMock) -> None:
    """delete removes a single object."""
    s3_storage.delete("file.txt")

    mock_s3_client.delete_object.assert_called_once_with(Bucket="test-bucket", Key="file.txt")


def test_delete_valid_aborts_without_client(
    s3_storage_no_client: S3Storage, mock_s3_client: NonCallableMagicMock
) -> None:
    """delete removes nothing when the S3 client is unavailable."""
    s3_storage_no_client.delete("file.txt")
    mock_s3_client.delete_object.assert_not_called()


def test_delete_valid_swallows_delete_errors(s3_storage: S3Storage, mock_s3_client: NonCallableMagicMock) -> None:
    """delete logs and swallows deletion failures."""
    mock_s3_client.delete_object.side_effect = RuntimeError("boom")
    s3_storage.delete("file.txt")
    mock_s3_client.delete_object.assert_called_once()


def test_deletefolder_valid_deletes_listed_objects(
    s3_storage: S3Storage,
    mock_s3_client: NonCallableMagicMock,
    mock_s3_paginator: NonCallableMagicMock,
) -> None:
    """delete_folder deletes all objects under a prefix."""
    mock_s3_paginator.paginate.return_value = [
        {"Contents": [{"Key": "folder/a.txt"}, {"Key": "folder/b.txt"}]},
    ]
    s3_storage.delete_folder("folder")

    mock_s3_client.delete_objects.assert_called_once_with(
        Bucket="test-bucket",
        Delete={"Objects": [{"Key": "folder/a.txt"}, {"Key": "folder/b.txt"}]},
    )


def test_deletefolder_valid_chunks_by_thousand(
    s3_storage: S3Storage,
    mock_s3_client: NonCallableMagicMock,
    mock_s3_paginator: NonCallableMagicMock,
) -> None:
    """delete_folder deletes at most 1000 objects per request."""
    mock_s3_paginator.paginate.return_value = [
        {"Contents": [{"Key": f"folder/{i}"} for i in range(1500)]},
    ]
    s3_storage.delete_folder("folder")

    assert compare("eq", mock_s3_client.delete_objects.call_count, 2)


@pytest.mark.parametrize(
    "pages",
    [[{"Contents": []}], [{}], []],
    ids=["empty_contents", "no_contents_key", "no_pages"],
)
def test_deletefolder_valid_skips_when_nothing_listed(
    s3_storage: S3Storage,
    mock_s3_client: NonCallableMagicMock,
    mock_s3_paginator: NonCallableMagicMock,
    pages: list[dict],
) -> None:
    """delete_folder deletes nothing when no object matches the prefix."""
    mock_s3_paginator.paginate.return_value = pages
    s3_storage.delete_folder("missing")

    mock_s3_client.delete_objects.assert_not_called()


def test_deletefolder_valid_skips_empty_pages(
    s3_storage: S3Storage,
    mock_s3_client: NonCallableMagicMock,
    mock_s3_paginator: NonCallableMagicMock,
) -> None:
    """delete_folder ignores pages without contents but deletes the others."""
    mock_s3_paginator.paginate.return_value = [{}, {"Contents": [{"Key": "folder/a.txt"}]}]
    s3_storage.delete_folder("folder")

    mock_s3_client.delete_objects.assert_called_once()


def test_deletefolder_valid_aborts_without_client(
    s3_storage_no_client: S3Storage, mock_s3_client: NonCallableMagicMock
) -> None:
    """delete_folder lists nothing when the S3 client is unavailable."""
    s3_storage_no_client.delete_folder("folder")
    mock_s3_client.get_paginator.assert_not_called()


def test_deletefolder_valid_swallows_errors(s3_storage: S3Storage, mock_s3_client: NonCallableMagicMock) -> None:
    """delete_folder logs and swallows deletion failures."""
    mock_s3_client.get_paginator.side_effect = RuntimeError("boom")
    s3_storage.delete_folder("folder")
    mock_s3_client.delete_objects.assert_not_called()


@pytest.mark.parametrize(
    ("cluster_name", "pages", "expected"),
    [
        (None, [{}, {"Contents": [{"Key": "file.txt"}]}], ["file.txt"]),
        ("cluster", [{"Contents": [{"Key": "cluster/folder/file.txt"}]}], ["folder/file.txt"]),
        ("cluster", [{"Contents": [{"Key": "other/file.txt"}]}], ["other/file.txt"]),
    ],
    ids=["skips_pages_without_contents", "strips_cluster_prefix", "keeps_foreign_key"],
)
def test_list_valid_yields_keys(
    mock_s3_backend: NonCallableMagicMock,
    mock_s3_paginator: NonCallableMagicMock,
    cluster_name: str | None,
    pages: list[dict],
    expected: list[str],
) -> None:
    """list yields object keys without the cluster prefix."""
    mock_s3_paginator.paginate.return_value = pages
    instance = S3Storage(mock_s3_backend, "bucket", cluster_name=cluster_name)

    assert compare("eq", list(instance.list("folder/")), expected)


def test_list_valid_swallows_errors(s3_storage: S3Storage, mock_s3_client: NonCallableMagicMock) -> None:
    """list logs and swallows listing failures."""
    mock_s3_client.get_paginator.side_effect = RuntimeError("boom")

    assert compare("eq", list(s3_storage.list("folder/")), [])


@pytest.mark.parametrize("method", ["list", "list_files_in_folder", "list_folders"])
def test_listing_valid_empty_without_client(s3_storage_no_client: S3Storage, method: str) -> None:
    """Listing methods yield nothing when the S3 client is unavailable."""
    assert compare("eq", list(getattr(s3_storage_no_client, method)("folder/")), [])


def test_listfilesinfolder_valid_delegates_to_list(
    s3_storage: S3Storage, mock_s3_paginator: NonCallableMagicMock
) -> None:
    """list_files_in_folder reuses list."""
    mock_s3_paginator.paginate.return_value = [{"Contents": [{"Key": "folder/file.txt"}]}]

    assert compare("eq", list(s3_storage.list_files_in_folder("folder/")), ["folder/file.txt"])


def test_listfolders_valid_yields_direct_children_under_cluster(
    mock_s3_backend: NonCallableMagicMock, mock_s3_paginator: NonCallableMagicMock
) -> None:
    """list_folders yields folder names below the cluster-scoped path, across pages."""
    mock_s3_paginator.paginate.return_value = [
        {"CommonPrefixes": [{"Prefix": "cluster/env/uuid-1/"}]},
        {"Contents": [{"Key": "cluster/env/file.txt"}]},
        {"CommonPrefixes": [{"Prefix": "cluster/env/uuid-2/"}]},
    ]
    instance = S3Storage(mock_s3_backend, "bucket", cluster_name="cluster")

    assert compare("eq", list(instance.list_folders("env/")), ["uuid-1", "uuid-2"])


def test_listfolders_valid_queries_delimited_prefix(
    mock_s3_backend: NonCallableMagicMock, mock_s3_paginator: NonCallableMagicMock
) -> None:
    """list_folders paginates with the cluster prefix and a slash delimiter."""
    mock_s3_paginator.paginate.return_value = []
    instance = S3Storage(mock_s3_backend, "bucket", cluster_name="cluster")
    list(instance.list_folders("env/"))

    mock_s3_paginator.paginate.assert_called_once_with(Bucket="bucket", Prefix="cluster/env/", Delimiter="/")


def test_listfolders_valid_skips_prefix_equal_to_path(
    s3_storage: S3Storage, mock_s3_paginator: NonCallableMagicMock
) -> None:
    """list_folders ignores a common prefix that equals the queried path."""
    mock_s3_paginator.paginate.return_value = [{"CommonPrefixes": [{"Prefix": "env/"}]}]

    assert compare("eq", list(s3_storage.list_folders("env")), [])


def test_listfolders_valid_swallows_errors(s3_storage: S3Storage, mock_s3_client: NonCallableMagicMock) -> None:
    """list_folders logs and swallows listing failures."""
    mock_s3_client.get_paginator.side_effect = RuntimeError("boom")

    assert compare("eq", list(s3_storage.list_folders("env")), [])


def test_restoresoftdeletedblob_invalid_raises_not_implemented(s3_storage: S3Storage) -> None:
    """restore_soft_deleted_blob is unsupported on S3."""
    with pytest.raises(NotImplementedError):
        s3_storage.restore_soft_deleted_blob("key")


def test_checkauthorization_valid_uploads_probe(
    s3_storage: S3Storage, mock_s3_client: NonCallableMagicMock, stub_s3_time: NonCallableMagicMock
) -> None:
    """check_authorization uploads a probe object to the bucket."""
    s3_storage.check_authorization()

    mock_s3_client.put_object.assert_called_once_with(Bucket="test-bucket", Key="temp_blob_for_checking", Body=b"Hi")


def test_checkauthorization_valid_deletes_probe(
    s3_storage: S3Storage, mock_s3_client: NonCallableMagicMock, stub_s3_time: NonCallableMagicMock
) -> None:
    """check_authorization deletes its probe object."""
    s3_storage.check_authorization()

    mock_s3_client.delete_object.assert_called_once_with(Bucket="test-bucket", Key="temp_blob_for_checking")


def test_checkauthorization_invalid_raises_when_no_client(
    s3_storage_no_client: S3Storage,
) -> None:
    """check_authorization fails when the client is unavailable."""
    with pytest.raises(RuntimeError, match="Authentication failed"):
        s3_storage_no_client.check_authorization()


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (NoCredentialsError(), "AWS credentials are correct"),
        (_client_error("403", "PutObject"), "permissions"),
        (_client_error("AccessDenied", "PutObject"), "permissions"),
        (_client_error("500", "PutObject"), "Unexpected error"),
        (RuntimeError("boom"), "Unexpected error"),
    ],
    ids=["no_credentials", "forbidden", "access_denied", "client_error", "generic_error"],
)
def test_checkauthorization_invalid_raises_runtime_error(
    s3_storage: S3Storage,
    mock_s3_client: NonCallableMagicMock,
    stub_s3_time: NonCallableMagicMock,
    error: Exception,
    message: str,
) -> None:
    """check_authorization maps AWS failures to RuntimeError."""
    mock_s3_client.put_object.side_effect = error

    with pytest.raises(RuntimeError, match=message):
        s3_storage.check_authorization()
