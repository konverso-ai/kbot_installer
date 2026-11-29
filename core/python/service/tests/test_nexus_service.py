"""Tests for service.nexus_service module."""

from pathlib import Path
from unittest.mock import ANY, NonCallableMagicMock, sentinel

import httpx
import pytest
from service.errors import NexusHttpError
from service import nexus_service
from service.nexus_service import REST_PREFIX, NexusService
from utils.utils_for_unit_tests import compare


def _status_error(status_code: int) -> httpx.HTTPStatusError:
    response = NonCallableMagicMock(spec_set=["status_code"])
    response.status_code = status_code
    return httpx.HTTPStatusError("boom", request=sentinel.request, response=response)


def test_init_valid_builds_base_url() -> None:
    """It builds the base URL from the host."""
    assert compare("eq", NexusService("nexus.example.com")._base_url, "https://nexus.example.com")  # noqa: SLF001


@pytest.mark.parametrize(
    ("repository_path", "expected"),
    [
        pytest.param("repo/f.txt", "repository/repo/f.txt", id="relative"),
        pytest.param("/repo/f.txt", "repository/repo/f.txt", id="absolute"),
    ],
)
@pytest.mark.asyncio
async def test_getfile_valid_downloads_repository_endpoint(mock_client, repository_path, expected) -> None:
    """It downloads the normalized repository endpoint to the target file."""
    await NexusService("h").get_file(repository_path, "/tmp/out")

    mock_client.download_file.assert_awaited_once_with("/tmp/out", expected)


@pytest.mark.asyncio
async def test_getfile_valid_returns_client_response(mock_client) -> None:
    """It returns the response of the client."""
    mock_client.download_file.return_value = sentinel.response

    assert compare("is", await NexusService("h").get_file("/r/f", "/tmp/out"), sentinel.response)


@pytest.mark.asyncio
async def test_getfile_valid_creates_client_with_auth_and_no_prefix(mock_client) -> None:
    """It builds the client on the base URL with the service's auth and no prefix."""
    await NexusService("h", auth=sentinel.auth).get_file("/r/f", "/tmp/out")

    nexus_service.AsyncAPIClient.assert_called_once_with("https://h", prefix="", auth=sentinel.auth)


@pytest.mark.asyncio
async def test_getfile_invalid_http_error_raises_nexus_error(mock_client) -> None:
    """It converts an HTTP status error to NexusHttpError."""
    mock_client.download_file.side_effect = _status_error(404)

    with pytest.raises(NexusHttpError):
        await NexusService("h").get_file("/r/f", "/tmp/out")


@pytest.mark.asyncio
async def test_getfile_invalid_http_error_keeps_status_code(mock_client) -> None:
    """It keeps the HTTP status code in the raised error."""
    mock_client.download_file.side_effect = _status_error(503)

    with pytest.raises(NexusHttpError, match=r"HttpError\(503,"):
        await NexusService("h").get_file("/r/f", "/tmp/out")


@pytest.mark.parametrize(
    ("repository_path", "expected"),
    [
        pytest.param("repo/f.txt", "repository/repo/f.txt", id="relative"),
        pytest.param("/repo/f.txt", "repository/repo/f.txt", id="absolute"),
    ],
)
@pytest.mark.asyncio
async def test_writefile_valid_streams_repository_endpoint(mock_client, repository_path, expected) -> None:
    """It streams the normalized repository endpoint into the stream."""
    await NexusService("h").write_file(repository_path, sentinel.stream)

    mock_client.download_to.assert_awaited_once_with(sentinel.stream, expected)


@pytest.mark.asyncio
async def test_writefile_invalid_http_error_raises_nexus_error(mock_client) -> None:
    """It converts an HTTP status error to NexusHttpError."""
    mock_client.download_to.side_effect = _status_error(404)

    with pytest.raises(NexusHttpError):
        await NexusService("h").write_file("/r/f", sentinel.stream)


@pytest.mark.asyncio
async def test_listassets_valid_delegates_to_list_repository(mocker) -> None:
    """It delegates to list_repository with the repository name."""
    service = NexusService("h")
    mock_list = mocker.patch.object(NexusService, "list_repository", autospec=True, return_value=sentinel.files)

    await service.list_assets("repo")

    mock_list.assert_awaited_once_with(service, "repo")


@pytest.mark.asyncio
async def test_listassets_valid_returns_repository_files(mocker) -> None:
    """It returns what list_repository returns."""
    mocker.patch.object(NexusService, "list_repository", autospec=True, return_value=sentinel.files)

    assert compare("is", await NexusService("h").list_assets(), sentinel.files)


@pytest.mark.asyncio
async def test_listrepository_valid_creates_rest_client(mock_client, mock_nexus_files) -> None:
    """It builds the client with the REST prefix."""
    mock_client.get.return_value = {}

    await NexusService("h", auth=sentinel.auth).list_repository("repo")

    nexus_service.AsyncAPIClient.assert_called_once_with("https://h", prefix=REST_PREFIX, auth=sentinel.auth)


@pytest.mark.parametrize(
    ("repository", "expected"),
    [
        pytest.param("repo", {"repository": "repo"}, id="repository"),
        pytest.param("", {}, id="no-repository"),
    ],
)
@pytest.mark.asyncio
async def test_listrepository_valid_requests_assets_with_params(
    mock_client, mock_nexus_files, repository, expected
) -> None:
    """It requests the assets endpoint with the repository parameter."""
    mock_client.get.return_value = {}

    await NexusService("h").list_repository(repository)

    mock_client.get.assert_awaited_once_with("v1/assets", params=expected)


@pytest.mark.asyncio
async def test_listrepository_valid_follows_continuation_token(mock_client, mock_nexus_files) -> None:
    """It requests the next page with the continuation token."""
    files = mock_nexus_files.empty.return_value
    tokens = iter(["tok-1", None])
    files.extend_from_json.side_effect = lambda _page: setattr(files, "continuation_token", next(tokens))
    mock_client.get.return_value = {}

    await NexusService("h").list_repository("repo")

    mock_client.get.assert_awaited_with("v1/assets", params={"repository": "repo", "continuationToken": "tok-1"})


@pytest.mark.asyncio
async def test_listrepository_valid_returns_empty_collection_without_token(mock_client, mock_nexus_files) -> None:
    """It returns the bound collection with its token cleared once pagination ends."""
    files = mock_nexus_files.empty.return_value
    tokens = iter(["tok-1", None])
    files.extend_from_json.side_effect = lambda _page: setattr(files, "continuation_token", next(tokens))
    mock_client.get.return_value = {}

    result = await NexusService("h").list_repository("repo")

    assert compare("is", result.continuation_token, None)


@pytest.mark.asyncio
async def test_listrepository_valid_extends_with_page(mock_client, mock_nexus_files) -> None:
    """It extends the collection with the fetched page."""
    mock_client.get.return_value = sentinel.page

    await NexusService("h").list_repository("repo")

    mock_nexus_files.empty.return_value.extend_from_json.assert_called_once_with(sentinel.page)


@pytest.mark.asyncio
async def test_listrepository_invalid_http_error_raises_nexus_error(mock_client, mock_nexus_files) -> None:
    """It converts an HTTP status error to NexusHttpError."""
    mock_client.get.side_effect = _status_error(500)

    with pytest.raises(NexusHttpError):
        await NexusService("h").list_repository("repo")


@pytest.mark.parametrize(
    ("repository", "expected"),
    [
        pytest.param("repo", {"repository": "repo"}, id="repository"),
        pytest.param(None, {}, id="no-repository"),
    ],
)
@pytest.mark.asyncio
async def test_search_valid_requests_search_endpoint(mock_client, mock_nexus_files, repository, expected) -> None:
    """It requests the search endpoint with the repository parameter."""
    mock_client.get.return_value = {}

    await NexusService("h").search(repository)

    mock_client.get.assert_awaited_once_with("v1/search", params=expected)


@pytest.mark.asyncio
async def test_search_valid_builds_files_from_payload(mock_client, mock_nexus_files) -> None:
    """It builds the files from the payload, bound to the service."""
    mock_client.get.return_value = sentinel.payload
    service = NexusService("h")

    await service.search()

    mock_nexus_files.from_json.assert_called_once_with(sentinel.payload, service=service)


@pytest.mark.asyncio
async def test_search_invalid_http_error_raises_nexus_error(mock_client, mock_nexus_files) -> None:
    """It converts an HTTP status error to NexusHttpError."""
    mock_client.get.side_effect = _status_error(500)

    with pytest.raises(NexusHttpError):
        await NexusService("h").search()


@pytest.mark.parametrize(
    ("repository_path", "expected"),
    [
        pytest.param("repo/f.txt", "repository/repo/f.txt", id="relative"),
        pytest.param("/repo/f.txt", "repository/repo/f.txt", id="absolute"),
    ],
)
@pytest.mark.asyncio
async def test_fileexists_valid_heads_repository_endpoint(mock_client, repository_path, expected) -> None:
    """It sends a HEAD request on the normalized repository endpoint."""
    await NexusService("h").file_exists(repository_path)

    mock_client.head.assert_awaited_once_with(expected)


@pytest.mark.parametrize(
    ("side_effect", "expected"),
    [
        pytest.param(None, True, id="reachable"),
        pytest.param(_status_error(404), False, id="status-error"),
    ],
)
@pytest.mark.asyncio
async def test_fileexists_valid_returns_reachability(mock_client, side_effect, expected) -> None:
    """It returns whether the HEAD request succeeded."""
    mock_client.head.side_effect = side_effect

    assert compare("eq", await NexusService("h").file_exists("/r/f"), expected)


@pytest.mark.parametrize(
    ("repository_path", "expected"),
    [
        pytest.param("repo/a.tar.gz", "/repo/a.tar.gz", id="relative"),
        pytest.param("/repo/a.tar.gz", "/repo/a.tar.gz", id="absolute"),
    ],
)
@pytest.mark.asyncio
async def test_downloadandextract_valid_extracts_into_target_dir(mocker, repository_path, expected) -> None:
    """It hands the normalized key and target Path to the extraction helper."""
    mock_extract = mocker.patch("service.nexus_service.download_and_extract_tar_gz", autospec=True)

    await NexusService("h").download_and_extract(repository_path, "/tmp/target")

    mock_extract.assert_called_once_with(ANY, expected, Path("/tmp/target"))


@pytest.mark.asyncio
async def test_downloadandextract_valid_downloader_writes_file_to_stream(mocker) -> None:
    """It provides a downloader that writes the repository file into the stream."""
    service = NexusService("h")
    mock_write = mocker.patch.object(NexusService, "write_file", autospec=True)
    mocker.patch(
        "service.nexus_service.download_and_extract_tar_gz",
        autospec=True,
        side_effect=lambda download_to, key, _target: download_to(key, sentinel.stream),
    )

    await service.download_and_extract("/repo/a.tar.gz", "/tmp/target")

    mock_write.assert_awaited_once_with(service, "/repo/a.tar.gz", sentinel.stream)
