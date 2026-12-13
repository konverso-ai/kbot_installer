"""Tests for service.nexus_file module."""

import pytest
from service.checksum import Checksum
from service.errors import NexusHttpError
from service.nexus_file import NexusFile
from utils.utils_for_unit_tests import compare


def test_fromjson_valid_binds_service(mock_service) -> None:
    """It binds the given service to the built file."""
    file = NexusFile.from_json({}, service=mock_service)

    assert compare("is", file._service, mock_service)  # noqa: SLF001


@pytest.mark.parametrize(
    ("key", "attribute", "value"),
    [
        ("path", "path", "/repo/file.txt"),
        ("repository", "repository", "repo"),
        ("downloadUrl", "download_url", "https://nexus/example"),
        ("contentType", "content_type", "application/zip"),
        ("lastModified", "last_modified", "2024-01-01T00:00:00Z"),
        ("lastDownloaded", "last_downloaded", "2024-01-02T00:00:00Z"),
        ("uploaderIp", "uploader_ip", "10.0.0.1"),
        ("fileSize", "file_size", 42),
        ("blobCreated", "blob_created", "2024-01-01T00:00:00Z"),
        ("blobStoreName", "blob_store_name", "default"),
        ("blobUpdated", "blob_updated", "2024-01-01T00:00:00Z"),
        ("blobRef", "blob_ref", "ref-1"),
        ("lastVerified", "last_verified", "2024-01-03T00:00:00Z"),
        ("raw", "raw", {"extra": "value"}),
    ],
)
def test_fromjson_valid_maps_payload_keys(mock_service, key, attribute, value) -> None:
    """It maps Nexus API keys to the model fields."""
    file = NexusFile.from_json({key: value}, service=mock_service)

    assert compare("eq", getattr(file, attribute), value)


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        pytest.param({}, Checksum(), id="missing"),
        pytest.param({"checksum": {"md5": "abc"}}, Checksum(md5="abc"), id="present"),
    ],
)
def test_fromjson_valid_builds_checksum(mock_service, data, expected) -> None:
    """It builds the checksum from the payload, empty when missing."""
    file = NexusFile.from_json(data, service=mock_service)

    assert compare("eq", file.checksum, expected)


def test_fromjson_valid_defaults_raw_to_empty_dict(mock_service) -> None:
    """It defaults raw to an empty dict."""
    file = NexusFile.from_json({}, service=mock_service)

    assert compare("eq", file.raw, {})


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        pytest.param({"path": "/repo/file.txt"}, "NexusFile(/repo/file.txt)", id="path"),
        pytest.param({}, "NexusFile(None)", id="no-path"),
    ],
)
def test_str_valid_includes_path(mock_service, data, expected) -> None:
    """It renders the path in its string form."""
    file = NexusFile.from_json(data, service=mock_service)

    assert compare("eq", str(file), expected)


def test_repr_valid_matches_str(mock_service) -> None:
    """It renders repr like str."""
    file = NexusFile.from_json({"path": "/repo/file.txt"}, service=mock_service)

    assert compare("eq", repr(file), str(file))


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        pytest.param("/releases/app/file.txt", "releases/app", id="nested"),
        pytest.param("/folder/file.txt", "folder", id="leading-slash"),
        pytest.param("file.txt", "file.txt", id="no-folder"),
        pytest.param(None, None, id="no-path"),
        pytest.param("", None, id="empty-path"),
    ],
)
def test_foldername_valid_returns_folder_portion(mock_service, path, expected) -> None:
    """It returns the folder of the normalized path."""
    file = NexusFile.from_json({"path": path}, service=mock_service)

    assert compare("eq", file.folder_name, expected)


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        pytest.param("/releases/app/file.txt", "file.txt", id="nested"),
        pytest.param("file.txt", "file.txt", id="no-folder"),
        pytest.param(None, None, id="no-path"),
    ],
)
def test_filename_valid_returns_last_segment(mock_service, path, expected) -> None:
    """It returns the last segment of the normalized path."""
    file = NexusFile.from_json({"path": path}, service=mock_service)

    assert compare("eq", file.file_name, expected)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("data", "expected"),
    [
        pytest.param(
            {"path": "/folder/file.txt", "repository": "my-repo"},
            "/my-repo/folder/file.txt",
            id="repository",
        ),
        pytest.param({"path": "/folder/file.txt"}, "//folder/file.txt", id="no-repository"),
    ],
)
async def test_download_valid_calls_service_with_full_path(mock_service, data, expected) -> None:
    """It downloads through the service using the repository-prefixed path."""
    file = NexusFile.from_json(data, service=mock_service)

    await file.download("/tmp/file.txt")

    mock_service.get_file.assert_awaited_once_with(expected, "/tmp/file.txt")


@pytest.mark.asyncio
async def test_download_invalid_without_path_raises(mock_service) -> None:
    """It raises NexusHttpError when the asset has no path."""
    file = NexusFile.from_json({}, service=mock_service)

    with pytest.raises(NexusHttpError):
        await file.download("/tmp/file.txt")
