"""Integration test for AsyncAPIClient.download_and_untar_file: extraction through the real system tar."""

import io
import tarfile
from collections.abc import Callable
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from utils.async_api_client import AsyncAPIClient
from utils.utils_for_unit_tests import compare

Handler = Callable[[httpx.Request], httpx.Response]


def _patched_async_client(handler: Handler):
    class _PatchedAsyncClient(httpx.AsyncClient):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    return patch("utils.async_api_client.httpx.AsyncClient", _PatchedAsyncClient)


def _build_tar_gz(content: bytes, name: str = "hello.txt") -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        info = tarfile.TarInfo(name=name)
        info.size = len(content)
        tar.addfile(info, io.BytesIO(content))
    return buffer.getvalue()


@pytest.mark.asyncio
async def test_downloadanduntarfile_valid_extracts_streamed_archive(tmp_path: Path) -> None:
    target_dir = tmp_path / "extracted"
    archive = _build_tar_gz(b"hello", name="hello.txt")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.path == "/archives/pkg.tar.gz":
            return httpx.Response(200, content=archive)
        return httpx.Response(404)

    with _patched_async_client(handler):
        async with AsyncAPIClient("https://example.com", prefix="") as client:
            await client.download_and_untar_file(target_dir, "archives/pkg.tar.gz")

    extracted = target_dir / "hello.txt"
    assert compare("eq", extracted.read_bytes(), b"hello")
