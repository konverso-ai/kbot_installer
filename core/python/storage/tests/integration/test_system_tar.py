"""Integration tests for storage.download_utils: extraction through the real system tar."""

import io
import shutil
import tarfile
from collections.abc import Callable
from pathlib import Path
from typing import IO
from unittest.mock import MagicMock, patch

import pytest
from utils.utils_for_unit_tests import compare

from storage.download_utils import (
    SystemTarError,
    download_and_extract_tar_gz,
    system_tar_gz_extractor,
)


def _write_tar_gz(path: Path, content: bytes, name: str = "hello.txt") -> None:
    with tarfile.open(path, mode="w:gz") as tar:
        info = tarfile.TarInfo(name=name)
        info.size = len(content)
        tar.addfile(info, io.BytesIO(content))


def _fake_download(archive: Path) -> Callable[[str, IO[bytes]], None]:
    def download_to(_key: str, stream: IO[bytes]) -> None:
        stream.write(archive.read_bytes())

    return download_to


@pytest.mark.skipif(shutil.which("tar") is None, reason="system tar is required")
def test_downloadandextracttargz_valid_streams_into_system_tar(tmp_path: Path) -> None:
    archive = tmp_path / "remote.tar.gz"
    target_dir = tmp_path / "extracted"
    _write_tar_gz(archive, b"stored", name="nested/file.txt")

    with patch("storage.download_utils._extract_tar_gz_with_python") as python_extract:
        download_and_extract_tar_gz(_fake_download(archive), "some/key.tar.gz", target_dir)

    python_extract.assert_not_called()
    assert compare("eq", (target_dir / "nested/file.txt").read_bytes(), b"stored")


@pytest.mark.skipif(shutil.which("false") is None, reason="false command is required")
def test_downloadandextracttargz_valid_tar_failure_falls_back_to_python(tmp_path: Path) -> None:
    archive = tmp_path / "remote.tar.gz"
    target_dir = tmp_path / "extracted"
    _write_tar_gz(archive, b"stored", name="file.txt")
    download_to = MagicMock(side_effect=_fake_download(archive))

    with patch("storage.download_utils.shutil.which", return_value=shutil.which("false")):
        download_and_extract_tar_gz(download_to, "some/key.tar.gz", target_dir)

    assert compare("eq", download_to.call_count, 2)
    assert compare("eq", (target_dir / "file.txt").read_bytes(), b"stored")


@pytest.mark.skipif(shutil.which("tar") is None, reason="system tar is required")
def test_downloadandextracttargz_invalid_download_error_propagates(tmp_path: Path) -> None:
    def failing_download(_key: str, stream: IO[bytes]) -> None:
        stream.write(b"partial")
        msg = "network down"
        raise ConnectionError(msg)

    with pytest.raises(ConnectionError, match="network down"):
        download_and_extract_tar_gz(failing_download, "some/key.tar.gz", tmp_path / "out")


@pytest.mark.skipif(shutil.which("tar") is None, reason="system tar is required")
def test_systemtargzextractor_invalid_archive_raises(tmp_path: Path) -> None:
    tar_bin = shutil.which("tar")
    assert tar_bin is not None

    with pytest.raises(SystemTarError):
        with system_tar_gz_extractor(tar_bin, tmp_path) as stream:
            stream.write(b"not a gzip archive")
