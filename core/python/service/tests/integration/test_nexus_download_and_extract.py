"""Integration tests for NexusService.download_and_extract: extraction through the real system tar."""

import io
import tarfile
from collections.abc import Callable
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from service.errors import NexusHttpError
from service.nexus_service import NexusService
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


class TestNexusServiceDownloadAndExtract:
    """Test cases for NexusService.download_and_extract."""

    @pytest.mark.asyncio
    async def test_downloadandextract_valid_extracts_archive(self, tmp_path: Path) -> None:
        """Test download_and_extract downloads and extracts a tar.gz archive."""
        target_dir = tmp_path / "extracted"
        archive = _build_tar_gz(b"hello", name="hello.txt")

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/repository/repo/archive.tar.gz":
                return httpx.Response(200, content=archive)
            return httpx.Response(404)

        service = NexusService("nexus.example.com")

        with _patched_async_client(handler):
            await service.download_and_extract("repo/archive.tar.gz", str(target_dir))

        assert compare("eq", (target_dir / "hello.txt").read_bytes(), b"hello")

    @pytest.mark.asyncio
    async def test_downloadandextract_valid_creates_target_dir(self, tmp_path: Path) -> None:
        """Test download_and_extract creates the target directory if missing."""
        target_dir = tmp_path / "nested" / "extracted"
        archive = _build_tar_gz(b"hello", name="hello.txt")

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=archive)

        service = NexusService("nexus.example.com")

        with _patched_async_client(handler):
            await service.download_and_extract("/repo/archive.tar.gz", str(target_dir))

        assert compare("eq", target_dir.is_dir(), True)

    @pytest.mark.asyncio
    async def test_downloadandextract_invalid_propagates_http_error(self, tmp_path: Path) -> None:
        """Test download_and_extract propagates Nexus HTTP errors from the download step."""
        target_dir = tmp_path / "extracted"
        service = NexusService("nexus.example.com")

        with patch.object(
            NexusService,
            "write_file",
            AsyncMock(side_effect=NexusHttpError(404, "Not found")),
        ):
            with pytest.raises(NexusHttpError):
                await service.download_and_extract("/repo/missing.tar.gz", str(target_dir))
