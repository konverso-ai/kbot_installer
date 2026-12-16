"""Integration tests for storage.download_utils: extraction through the real system tar."""

from pathlib import Path

import pytest

from storage.download_utils import (
    SystemTarError,
    download_and_extract_tar_gz,
    system_tar_gz_extractor,
)
from utils.utils_for_unit_tests import compare


def test_downloadandextracttargz_valid_streams_into_system_tar(tmp_path: Path, tar_bin: str, fake_download) -> None:
    download_and_extract_tar_gz(fake_download, "some/key.tar.gz", tmp_path / "extracted")
    assert compare("eq", (tmp_path / "extracted/nested/file.txt").read_bytes(), b"stored")


def test_downloadandextracttargz_valid_streaming_downloads_once(tmp_path: Path, tar_bin: str, fake_download) -> None:
    download_and_extract_tar_gz(fake_download, "some/key.tar.gz", tmp_path / "extracted")
    assert compare("eq", fake_download.calls, 1)


def test_downloadandextracttargz_valid_tar_failure_extracts_with_python(
    tmp_path: Path, false_bin: str, fake_download, mocker
) -> None:
    mocker.patch("storage.download_utils.shutil.which", autospec=True, return_value=false_bin)
    download_and_extract_tar_gz(fake_download, "some/key.tar.gz", tmp_path / "extracted")
    assert compare("eq", (tmp_path / "extracted/nested/file.txt").read_bytes(), b"stored")


def test_downloadandextracttargz_valid_tar_failure_downloads_again(
    tmp_path: Path, false_bin: str, fake_download, mocker
) -> None:
    mocker.patch("storage.download_utils.shutil.which", autospec=True, return_value=false_bin)
    download_and_extract_tar_gz(fake_download, "some/key.tar.gz", tmp_path / "extracted")
    assert compare("eq", fake_download.calls, 2)


def test_downloadandextracttargz_invalid_download_error_propagates(tmp_path: Path, tar_bin: str) -> None:
    def failing_download(_key: str, stream) -> None:
        stream.write(b"partial")
        msg = "network down"
        raise ConnectionError(msg)

    with pytest.raises(ConnectionError, match="network down"):
        download_and_extract_tar_gz(failing_download, "some/key.tar.gz", tmp_path / "out")


def test_systemtargzextractor_invalid_archive_raises(tmp_path: Path, tar_bin: str) -> None:
    with pytest.raises(SystemTarError), system_tar_gz_extractor(tar_bin, tmp_path) as stream:
        stream.write(b"not a gzip archive")
