"""Integration test for AsyncAPIClient.download_and_untar_file: extraction through the real archive helper."""

from pathlib import Path

import httpx
import pytest
from utils.async_api_client import AsyncAPIClient
from utils.utils_for_unit_tests import compare


@pytest.mark.asyncio
async def test_downloadanduntarfile_valid_extracts_streamed_archive(fake_http, make_tar_gz, tmp_path: Path) -> None:
    target_dir = tmp_path / "extracted"
    fake_http(lambda _request: httpx.Response(200, content=make_tar_gz(b"hello")))

    async with AsyncAPIClient("https://example.com", prefix="") as client:
        await client.download_and_untar_file(target_dir, "archives/pkg.tar.gz")

    assert compare("eq", (target_dir / "hello.txt").read_bytes(), b"hello")
