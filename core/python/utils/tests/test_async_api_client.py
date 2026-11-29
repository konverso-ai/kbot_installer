"""Tests for utils.async_api_client module."""

import io
import json
from pathlib import Path

import httpx
import pytest
from utils.async_api_client import AsyncAPIClient
from utils.utils_for_unit_tests import compare

URL = "https://example.com"
OK = {"ok": True}


def _json_ok(_request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json=OK)


def _status(code: int):
    return lambda _request: httpx.Response(code)


async def _value(value: int) -> int:
    return value


async def _fail() -> int:
    msg = "boom"
    raise ValueError(msg)


@pytest.mark.parametrize(
    ("base_url", "prefix", "expected_base_url"),
    [
        (URL, "api", f"{URL}/api"),
        (URL, "", URL),
    ],
)
@pytest.mark.asyncio
async def test_aenter_valid_builds_base_url(mocker, base_url, prefix, expected_base_url) -> None:
    mock_client = mocker.patch("utils.async_api_client.httpx.AsyncClient", autospec=True)

    async with AsyncAPIClient(base_url, prefix=prefix):
        pass

    assert compare("eq", mock_client.call_args.kwargs["base_url"], expected_base_url)


@pytest.mark.asyncio
async def test_aenter_valid_passes_auth_and_client_options(mocker) -> None:
    mock_client = mocker.patch("utils.async_api_client.httpx.AsyncClient", autospec=True)
    auth = httpx.BasicAuth("user", "pass")

    async with AsyncAPIClient(URL, prefix="", auth=auth):
        pass

    mock_client.assert_called_once_with(
        base_url=URL, auth=auth, timeout=30, follow_redirects=True
    )


@pytest.mark.asyncio
async def test_aenter_valid_returns_self(mocker) -> None:
    mocker.patch("utils.async_api_client.httpx.AsyncClient", autospec=True)
    client = AsyncAPIClient(URL, prefix="")

    async with client as entered:
        pass

    assert compare("is", entered, client)


@pytest.mark.asyncio
async def test_aexit_valid_closes_client(mocker) -> None:
    mock_client = mocker.patch("utils.async_api_client.httpx.AsyncClient", autospec=True)

    async with AsyncAPIClient(URL, prefix=""):
        pass

    mock_client.return_value.aclose.assert_awaited_once_with()


@pytest.mark.asyncio
async def test_aexit_valid_without_client_returns_none() -> None:
    client = AsyncAPIClient(URL, prefix="")

    assert compare("is", await client.__aexit__(None, None, None), None)


@pytest.mark.parametrize(
    ("method_name", "args", "expected"),
    [
        pytest.param("get", ("items",), OK, id="get"),
        pytest.param("head", ("items",), {}, id="head"),
        pytest.param("post", ("items", {"a": 1}), OK, id="post"),
        pytest.param("put", ("items", {"a": 1}), OK, id="put"),
        pytest.param("patch", ("items", {"a": 1}), OK, id="patch"),
        pytest.param("delete", ("items",), OK, id="delete-body"),
    ],
)
@pytest.mark.asyncio
async def test_asyncapiclient_valid_returns_decoded_response(fake_http, method_name, args, expected) -> None:
    fake_http(_json_ok)

    async with AsyncAPIClient(URL, prefix="") as client:
        result = await getattr(client, method_name)(*args)

    assert compare("eq", result, expected)


@pytest.mark.parametrize(
    ("method_name", "args", "expected"),
    [
        pytest.param("get", ("items",), ("GET", "/items"), id="get"),
        pytest.param("head", ("items",), ("HEAD", "/items"), id="head"),
        pytest.param("post", ("items", {"a": 1}), ("POST", "/items"), id="post"),
        pytest.param("put", ("items/1", {"a": 1}), ("PUT", "/items/1"), id="put"),
        pytest.param("patch", ("items/1", {"a": 1}), ("PATCH", "/items/1"), id="patch"),
        pytest.param("delete", ("items/1",), ("DELETE", "/items/1"), id="delete"),
    ],
)
@pytest.mark.asyncio
async def test_asyncapiclient_valid_sends_expected_request(fake_http, method_name, args, expected) -> None:
    requests = fake_http(_json_ok)

    async with AsyncAPIClient(URL, prefix="") as client:
        await getattr(client, method_name)(*args)

    assert compare("eq", (requests[0].method, requests[0].url.path), expected)


@pytest.mark.parametrize("method_name", ["post", "put", "patch"])
@pytest.mark.asyncio
async def test_asyncapiclient_valid_sends_json_body(fake_http, method_name) -> None:
    requests = fake_http(_json_ok)

    async with AsyncAPIClient(URL, prefix="") as client:
        await getattr(client, method_name)("items", {"name": "alice"})

    assert compare("eq", json.loads(requests[0].content), {"name": "alice"})


@pytest.mark.asyncio
async def test_get_valid_sends_query_params(fake_http) -> None:
    requests = fake_http(_json_ok)

    async with AsyncAPIClient(URL, prefix="") as client:
        await client.get("items", params={"q": "x"})

    assert compare("eq", requests[0].url.query, b"q=x")


@pytest.mark.asyncio
async def test_delete_valid_returns_empty_dict_on_204(fake_http) -> None:
    fake_http(_status(204))

    async with AsyncAPIClient(URL, prefix="") as client:
        result = await client.delete("items/1")

    assert compare("eq", result, {})


@pytest.mark.asyncio
async def test_postform_valid_posts_multipart_when_files_given(fake_http) -> None:
    requests = fake_http(_status(201))

    async with AsyncAPIClient(URL, prefix="") as client:
        await client.post_form("files/", files={"ufile": io.BytesIO(b"x")})

    assert compare("in", "multipart/form-data", requests[0].headers["content-type"])


@pytest.mark.asyncio
async def test_postform_valid_drops_none_fields(fake_http) -> None:
    requests = fake_http(_status(201))

    async with AsyncAPIClient(URL, prefix="") as client:
        await client.post_form(
            "files/",
            data={"folder_uuid": None, "override": True},
            files={"ufile": io.BytesIO(b"x")},
        )

    assert compare("not_in", 'name="folder_uuid"', requests[0].content.decode(errors="replace"))


@pytest.mark.asyncio
async def test_postform_valid_keeps_non_none_fields(fake_http) -> None:
    requests = fake_http(_status(201))

    async with AsyncAPIClient(URL, prefix="") as client:
        await client.post_form(
            "files/",
            data={"folder_uuid": None, "override": True},
            files={"ufile": io.BytesIO(b"x")},
        )

    assert compare("in", 'name="override"', requests[0].content.decode(errors="replace"))


@pytest.mark.asyncio
async def test_postform_valid_overrides_timeout_for_one_request(fake_http) -> None:
    requests = fake_http(_status(201))

    async with AsyncAPIClient(URL, prefix="") as client:
        await client.post_form("files/", timeout=99)

    assert compare("eq", requests[0].extensions["timeout"]["read"], 99)


@pytest.mark.asyncio
async def test_postform_valid_keeps_client_timeout_by_default(fake_http) -> None:
    requests = fake_http(_status(201))

    async with AsyncAPIClient(URL, prefix="") as client:
        await client.post_form("files/")

    assert compare("eq", requests[0].extensions["timeout"]["read"], 30)


@pytest.mark.asyncio
async def test_postform_valid_sends_urlencoded_body_and_returns_204(fake_http) -> None:
    requests = fake_http(_status(204))

    async with AsyncAPIClient(URL, prefix="") as client:
        response = await client.post_form("oauth2/save", data={"state": "s", "url": "u"})

    assert compare("eq", (response.status_code, requests[0].content), (204, b"state=s&url=u"))


@pytest.mark.parametrize(
    ("method_name", "args"),
    [
        pytest.param("get", ("items",), id="get"),
        pytest.param("head", ("items",), id="head"),
        pytest.param("post", ("items", {"a": 1}), id="post"),
        pytest.param("put", ("items", {"a": 1}), id="put"),
        pytest.param("patch", ("items", {"a": 1}), id="patch"),
        pytest.param("delete", ("items",), id="delete"),
        pytest.param("post_form", ("items",), id="post_form"),
        pytest.param("download_file", ("unused.bin", "items"), id="download_file"),
        pytest.param("download_to", (io.BytesIO(), "items"), id="download_to"),
    ],
)
@pytest.mark.asyncio
async def test_asyncapiclient_invalid_raises_on_http_error(fake_http, method_name, args) -> None:
    fake_http(_status(500))

    async with AsyncAPIClient(URL, prefix="") as client:
        with pytest.raises(httpx.HTTPStatusError):
            await getattr(client, method_name)(*args)


@pytest.mark.parametrize(
    ("method_name", "args"),
    [
        ("get", ("items",)),
        ("head", ("items",)),
        ("post", ("items", {"a": 1})),
        ("put", ("items", {"a": 1})),
        ("patch", ("items", {"a": 1})),
        ("delete", ("items",)),
        ("post_form", ("items",)),
        ("get_multiple", (iter(["items"]),)),
        ("post_multiple", (iter([("items", {"a": 1})]),)),
        ("post_multiple_semaphore", ([],)),
        ("post_multiple_batches", ([],)),
        ("upload_file", ("file.txt", "folder-1")),
        ("download_file", ("file.txt", "files/1")),
        ("download_to", (io.BytesIO(), "files/1")),
        ("download_and_untar_file", ("/tmp/target", "archives/pkg.tar.gz")),
    ],
)
@pytest.mark.asyncio
async def test_asyncapiclient_invalid_raises_without_context(method_name, args) -> None:
    client = AsyncAPIClient(URL, prefix="")

    with pytest.raises(RuntimeError):
        await getattr(client, method_name)(*args)


@pytest.mark.asyncio
async def test_getmultiple_valid_returns_parallel_results(fake_http) -> None:
    fake_http(lambda request: httpx.Response(200, json={"name": request.url.path.strip("/")}))

    async with AsyncAPIClient(URL, prefix="") as client:
        results = await client.get_multiple(iter(["a", "b"]))

    assert compare("eq", results, [{"name": "a"}, {"name": "b"}])


@pytest.mark.asyncio
async def test_postmultiple_valid_returns_parallel_results(fake_http) -> None:
    fake_http(_json_ok)

    async with AsyncAPIClient(URL, prefix="") as client:
        results = await client.post_multiple(iter([("users", {"name": "alice"}), ("users", {"name": "bob"})]))

    assert compare("eq", results, [OK, OK])


@pytest.mark.asyncio
async def test_postmultiplesemaphore_valid_runs_coroutines(fake_http) -> None:
    fake_http(_json_ok)

    async with AsyncAPIClient(URL, prefix="") as client:
        results = await client.post_multiple_semaphore([_value(1), _value(2)], max_concurrent=1)

    assert compare("eq", results, [1, 2])


@pytest.mark.asyncio
async def test_postmultiplesemaphore_valid_returns_exceptions_in_place(fake_http) -> None:
    fake_http(_json_ok)

    async with AsyncAPIClient(URL, prefix="") as client:
        results = await client.post_multiple_semaphore([_value(1), _fail()])

    assert compare("eq", [type(r) for r in results], [int, ValueError])


@pytest.mark.asyncio
async def test_postmultiplebatches_valid_processes_batches(fake_http) -> None:
    fake_http(_json_ok)

    async with AsyncAPIClient(URL, prefix="") as client:
        results = await client.post_multiple_batches(
            [_value(1), _value(2), _value(3)], max_concurrent=2, batch_size=2
        )

    assert compare("eq", results, [1, 2, 3])


@pytest.mark.asyncio
async def test_uploadfile_valid_posts_to_files_endpoint(fake_http, tmp_path: Path) -> None:
    file_path = tmp_path / "sample.txt"
    file_path.write_text("content", encoding="utf-8")
    requests = fake_http(_status(201))

    async with AsyncAPIClient(URL, prefix="") as client:
        await client.upload_file(str(file_path), folder_uuid="folder-1", override=False)

    assert compare("eq", (requests[0].method, requests[0].url.path), ("POST", "/files/"))


@pytest.mark.asyncio
async def test_uploadfile_valid_sends_folder_and_content(fake_http, tmp_path: Path) -> None:
    file_path = tmp_path / "sample.txt"
    file_path.write_text("content", encoding="utf-8")
    requests = fake_http(_status(201))

    async with AsyncAPIClient(URL, prefix="") as client:
        await client.upload_file(str(file_path), folder_uuid="folder-1")

    body = requests[0].content.decode(errors="replace")
    assert compare("eq", ("folder-1" in body, "content" in body), (True, True))


@pytest.mark.asyncio
async def test_uploadfile_valid_returns_response(fake_http, tmp_path: Path) -> None:
    file_path = tmp_path / "sample.txt"
    file_path.write_text("content", encoding="utf-8")
    fake_http(_status(201))

    async with AsyncAPIClient(URL, prefix="") as client:
        response = await client.upload_file(str(file_path), folder_uuid="folder-1")

    assert compare("eq", response.status_code, 201)


@pytest.mark.asyncio
async def test_uploadfile_invalid_raises_on_http_error(fake_http, tmp_path: Path) -> None:
    file_path = tmp_path / "sample.txt"
    file_path.write_text("content", encoding="utf-8")
    fake_http(_status(500))

    async with AsyncAPIClient(URL, prefix="") as client:
        with pytest.raises(httpx.HTTPStatusError):
            await client.upload_file(str(file_path), folder_uuid="folder-1")


@pytest.mark.asyncio
async def test_downloadfile_valid_writes_streamed_content(fake_http, tmp_path: Path) -> None:
    destination = tmp_path / "downloaded.bin"
    fake_http(lambda _request: httpx.Response(200, content=b"file-content"))

    async with AsyncAPIClient(URL, prefix="") as client:
        await client.download_file(str(destination), "files/1")

    assert compare("eq", destination.read_bytes(), b"file-content")


@pytest.mark.asyncio
async def test_downloadfile_valid_returns_response(fake_http, tmp_path: Path) -> None:
    fake_http(lambda _request: httpx.Response(200, content=b"file-content"))

    async with AsyncAPIClient(URL, prefix="") as client:
        response = await client.download_file(str(tmp_path / "downloaded.bin"), "files/1")

    assert compare("eq", response.status_code, 200)


@pytest.mark.asyncio
async def test_downloadto_valid_writes_streamed_content(fake_http) -> None:
    stream = io.BytesIO()
    fake_http(lambda _request: httpx.Response(200, content=b"file-content"))

    async with AsyncAPIClient(URL, prefix="") as client:
        await client.download_to(stream, "files/1")

    assert compare("eq", stream.getvalue(), b"file-content")


@pytest.mark.asyncio
async def test_downloadto_valid_returns_response(fake_http) -> None:
    fake_http(lambda _request: httpx.Response(200, content=b"file-content"))

    async with AsyncAPIClient(URL, prefix="") as client:
        response = await client.download_to(io.BytesIO(), "files/1")

    assert compare("eq", response.status_code, 200)


@pytest.mark.asyncio
async def test_downloadanduntarfile_valid_extracts_downloaded_archive(mocker, fake_http, tmp_path: Path) -> None:
    mock_extract = mocker.patch("utils.async_api_client.extract_tar_gz_archive", autospec=True)
    fake_http(lambda _request: httpx.Response(200, content=b"archive"))
    target_dir = tmp_path / "extracted"

    async with AsyncAPIClient(URL, prefix="") as client:
        await client.download_and_untar_file(target_dir, "archives/pkg.tar.gz")

    mock_extract.assert_called_once_with(mocker.ANY, target_dir)


@pytest.mark.asyncio
async def test_downloadanduntarfile_valid_creates_target_dir(mocker, fake_http, tmp_path: Path) -> None:
    mocker.patch("utils.async_api_client.extract_tar_gz_archive", autospec=True)
    fake_http(lambda _request: httpx.Response(200, content=b"archive"))
    target_dir = tmp_path / "nested" / "extracted"

    async with AsyncAPIClient(URL, prefix="") as client:
        await client.download_and_untar_file(str(target_dir), "archives/pkg.tar.gz")

    assert compare("is", target_dir.is_dir(), True)


@pytest.mark.asyncio
async def test_downloadanduntarfile_valid_removes_temporary_archive(mocker, fake_http, tmp_path: Path) -> None:
    mock_extract = mocker.patch("utils.async_api_client.extract_tar_gz_archive", autospec=True)
    fake_http(lambda _request: httpx.Response(200, content=b"archive"))

    async with AsyncAPIClient(URL, prefix="") as client:
        await client.download_and_untar_file(tmp_path / "extracted", "archives/pkg.tar.gz")

    assert compare("is", mock_extract.call_args.args[0].exists(), False)


@pytest.mark.asyncio
async def test_downloadanduntarfile_invalid_raises_on_http_error(mocker, fake_http, tmp_path: Path) -> None:
    mocker.patch("utils.async_api_client.extract_tar_gz_archive", autospec=True)
    fake_http(_status(404))

    async with AsyncAPIClient(URL, prefix="") as client:
        with pytest.raises(httpx.HTTPStatusError):
            await client.download_and_untar_file(tmp_path / "extracted", "archives/missing.tar.gz")
