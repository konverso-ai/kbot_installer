"""Tests for storage.download_utils module."""

import subprocess
from contextlib import suppress
from pathlib import Path
from unittest.mock import ANY

import pytest

from storage.download_utils import (
    SystemTarError,
    _extract_tar_gz_with_python,
    download_and_extract_tar_gz,
    extract_tar_gz_archive,
    system_tar_gz_extractor,
)
from utils.utils_for_unit_tests import compare

TAR = "/usr/bin/tar"


# --- download_utils ---


# --- extract_tar_gz_archive ---


def test_extracttargzarchive_valid_runs_system_tar(tmp_path: Path, mock_which, mock_run, mock_python_extract) -> None:
    mock_which.return_value = TAR
    extract_tar_gz_archive(tmp_path / "pkg.tar.gz", tmp_path / "out")
    mock_run.assert_called_once_with(
        [TAR, "-xzf", str(tmp_path / "pkg.tar.gz"), "-C", str(tmp_path / "out")],
        capture_output=True,
        text=True,
        check=False,
    )


def test_extracttargzarchive_valid_system_tar_success_skips_python(
    tmp_path: Path, mock_which, mock_run, mock_python_extract
) -> None:
    mock_which.return_value = TAR
    extract_tar_gz_archive(tmp_path / "pkg.tar.gz", tmp_path / "out")
    mock_python_extract.assert_not_called()


@pytest.mark.parametrize(
    ("stderr", "stdout"),
    [
        pytest.param("boom", "", id="stderr"),
        pytest.param("", "boom", id="stdout"),
        pytest.param("", "", id="silent"),
    ],
)
def test_extracttargzarchive_valid_system_tar_failure_falls_back(
    tmp_path: Path, mock_which, mock_run, mock_python_extract, stderr: str, stdout: str
) -> None:
    mock_which.return_value = TAR
    mock_run.return_value = subprocess.CompletedProcess([], 2, stdout=stdout, stderr=stderr)
    extract_tar_gz_archive(tmp_path / "pkg.tar.gz", tmp_path / "out")
    mock_python_extract.assert_called_once_with(tmp_path / "pkg.tar.gz", tmp_path / "out")


def test_extracttargzarchive_valid_without_tar_uses_python(tmp_path: Path, mock_which, mock_python_extract) -> None:
    extract_tar_gz_archive(tmp_path / "pkg.tar.gz", tmp_path / "out")
    mock_python_extract.assert_called_once_with(tmp_path / "pkg.tar.gz", tmp_path / "out")


def test_extracttargzarchive_valid_creates_target_dir(tmp_path: Path, mock_which, mock_python_extract) -> None:
    extract_tar_gz_archive(tmp_path / "pkg.tar.gz", tmp_path / "a" / "out")
    assert compare("is", (tmp_path / "a" / "out").is_dir(), True)


def test_extracttargzarchive_invalid_missing_archive_raises(tmp_path: Path, mock_which) -> None:
    with pytest.raises(FileNotFoundError):
        extract_tar_gz_archive(tmp_path / "missing.tar.gz", tmp_path / "out")


# --- _extract_tar_gz_with_python ---


def test_extracttargzwithpython_valid_extracts_every_member(tmp_path: Path, make_tar_gz, mocker) -> None:
    mock_member = mocker.patch("storage.download_utils.extract_tar_member", autospec=True)
    _extract_tar_gz_with_python(make_tar_gz({"a.txt": b"a", "b.txt": b"b"}), tmp_path / "out")
    assert compare("eq", mock_member.call_count, 2)


def test_extracttargzwithpython_valid_passes_target_dir(tmp_path: Path, make_tar_gz, mocker) -> None:
    mock_member = mocker.patch("storage.download_utils.extract_tar_member", autospec=True)
    _extract_tar_gz_with_python(make_tar_gz(), tmp_path / "out")
    mock_member.assert_called_once_with(ANY, ANY, tmp_path / "out")


# --- system_tar_gz_extractor ---


def test_systemtargzextractor_valid_yields_process_stdin(tmp_path: Path, mock_tar_process) -> None:
    with system_tar_gz_extractor(TAR, tmp_path) as stream:
        pass
    assert compare("is", stream, mock_tar_process.stdin)


def test_systemtargzextractor_valid_closes_stdin(tmp_path: Path, mock_tar_process) -> None:
    with system_tar_gz_extractor(TAR, tmp_path):
        pass
    mock_tar_process.stdin.close.assert_called_once_with()


def test_systemtargzextractor_valid_close_broken_pipe_is_ignored(tmp_path: Path, mock_tar_process) -> None:
    mock_tar_process.stdin.close.side_effect = BrokenPipeError
    with system_tar_gz_extractor(TAR, tmp_path):
        pass
    mock_tar_process.wait.assert_called_once_with()


def test_systemtargzextractor_valid_starts_tar_on_stdin(tmp_path: Path, mock_popen) -> None:
    with system_tar_gz_extractor(TAR, tmp_path):
        pass
    mock_popen.assert_called_once_with([TAR, "-xzf", "-", "-C", str(tmp_path)], stdin=subprocess.PIPE, stderr=ANY)


def test_systemtargzextractor_invalid_tar_exit_code_raises(
    tmp_path: Path, mock_tar_process, isolated_tempdir: Path
) -> None:
    mock_tar_process.wait.return_value = 1
    mock_tar_process.returncode = 1
    with pytest.raises(SystemTarError, match="tar exited with code 1"), system_tar_gz_extractor(TAR, tmp_path):
        pass


def test_systemtargzextractor_invalid_broken_pipe_reports_tar_error(
    tmp_path: Path, mock_tar_process, isolated_tempdir: Path
) -> None:
    mock_tar_process.returncode = 2
    with pytest.raises(SystemTarError, match="tar exited with code 2"), system_tar_gz_extractor(TAR, tmp_path):
        raise BrokenPipeError


def test_systemtargzextractor_invalid_tar_already_exited_reraises_original(
    tmp_path: Path, mock_tar_process, isolated_tempdir: Path
) -> None:
    mock_tar_process.poll.return_value = 0
    with pytest.raises(ValueError, match="body"), system_tar_gz_extractor(TAR, tmp_path):
        raise ValueError("body")  # noqa: EM101, TRY003


def test_systemtargzextractor_invalid_body_error_reraises(
    tmp_path: Path, mock_tar_process, isolated_tempdir: Path
) -> None:
    with pytest.raises(ValueError, match="body"), system_tar_gz_extractor(TAR, tmp_path):
        raise ValueError("body")  # noqa: EM101, TRY003


def test_systemtargzextractor_valid_body_error_kills_running_tar(
    tmp_path: Path, mock_tar_process, isolated_tempdir: Path
) -> None:
    with suppress(ValueError), system_tar_gz_extractor(TAR, tmp_path):
        raise ValueError("body")  # noqa: EM101, TRY003
    mock_tar_process.kill.assert_called_once_with()


# --- download_and_extract_tar_gz ---


def test_downloadandextracttargz_valid_streams_into_system_tar(
    tmp_path: Path, mock_which, stub_extractor_stream, mock_download_to, mock_python_extract
) -> None:
    mock_which.return_value = TAR
    download_and_extract_tar_gz(mock_download_to, "some/key.tar.gz", tmp_path / "out")
    mock_download_to.assert_called_once_with("some/key.tar.gz", stub_extractor_stream)


def test_downloadandextracttargz_valid_system_tar_success_skips_python(
    tmp_path: Path, mock_which, stub_extractor_stream, mock_download_to, mock_python_extract
) -> None:
    mock_which.return_value = TAR
    download_and_extract_tar_gz(mock_download_to, "some/key.tar.gz", tmp_path / "out")
    mock_python_extract.assert_not_called()


def test_downloadandextracttargz_valid_tar_failure_extracts_with_python(
    tmp_path: Path, mock_which, mocker, mock_download_to, mock_python_extract, isolated_tempdir
) -> None:
    mock_which.return_value = TAR
    mocker.patch(
        "storage.download_utils.system_tar_gz_extractor",
        autospec=True,
        side_effect=SystemTarError("tar failed"),
    )
    download_and_extract_tar_gz(mock_download_to, "some/key.tar.gz", tmp_path / "out")
    mock_python_extract.assert_called_once_with(ANY, tmp_path / "out")


def test_downloadandextracttargz_valid_without_tar_extracts_with_python(
    tmp_path: Path, mock_which, mock_download_to, mock_python_extract, isolated_tempdir
) -> None:
    download_and_extract_tar_gz(mock_download_to, "some/key.tar.gz", tmp_path / "out")
    mock_python_extract.assert_called_once_with(ANY, tmp_path / "out")


def test_downloadandextracttargz_valid_without_tar_downloads_key(
    tmp_path: Path, mock_which, mock_download_to, mock_python_extract, isolated_tempdir
) -> None:
    download_and_extract_tar_gz(mock_download_to, "some/key.tar.gz", tmp_path / "out")
    mock_download_to.assert_called_once_with("some/key.tar.gz", ANY)


def test_downloadandextracttargz_valid_removes_temp_archive(
    tmp_path: Path, mock_which, mock_download_to, mock_python_extract, isolated_tempdir
) -> None:
    download_and_extract_tar_gz(mock_download_to, "some/key.tar.gz", tmp_path / "out")
    assert compare("eq", list(isolated_tempdir.iterdir()), [])


def test_downloadandextracttargz_valid_creates_target_dir(
    tmp_path: Path, mock_which, mock_download_to, mock_python_extract, isolated_tempdir
) -> None:
    download_and_extract_tar_gz(mock_download_to, "some/key.tar.gz", tmp_path / "a" / "out")
    assert compare("is", (tmp_path / "a" / "out").is_dir(), True)


def test_downloadandextracttargz_invalid_download_error_propagates(
    tmp_path: Path, mock_which, mock_download_to, mock_python_extract, isolated_tempdir
) -> None:
    mock_download_to.side_effect = ConnectionError("network down")
    with pytest.raises(ConnectionError, match="network down"):
        download_and_extract_tar_gz(mock_download_to, "some/key.tar.gz", tmp_path / "out")
