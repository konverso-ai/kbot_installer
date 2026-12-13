"""Shared fixtures for the storage integration tests (real system tar)."""

import io
import shutil
import tarfile
from collections.abc import Callable
from pathlib import Path
from typing import IO

import pytest


@pytest.fixture
def tar_bin() -> str:
    """Provide the path of the system ``tar`` executable.

    Replaces: nothing.
    Kind: data.
    Behaviour: returns ``shutil.which("tar")``; skips the test when ``tar`` is missing.
    Not exercised: systems without ``tar``.
    Scope: function.
    """
    path = shutil.which("tar")
    if path is None:
        pytest.skip("system tar is required")
    return path


@pytest.fixture
def false_bin() -> str:
    """Provide the path of the system ``false`` executable (a ``tar`` that always fails).

    Replaces: nothing.
    Kind: data.
    Behaviour: returns ``shutil.which("false")``; skips the test when missing.
    Not exercised: systems without ``false``.
    Scope: function.
    """
    path = shutil.which("false")
    if path is None:
        pytest.skip("false command is required")
    return path


@pytest.fixture
def remote_archive(tmp_path: Path) -> Path:
    """Build a real ``.tar.gz`` holding ``nested/file.txt`` (content ``stored``).

    Replaces: nothing.
    Kind: data.
    Behaviour: archive written under ``tmp_path``.
    Not exercised: archives with links or special members.
    Scope: function.
    """
    path = tmp_path / "remote.tar.gz"
    with tarfile.open(path, mode="w:gz") as tar:
        info = tarfile.TarInfo(name="nested/file.txt")
        info.size = len(b"stored")
        tar.addfile(info, io.BytesIO(b"stored"))
    return path


@pytest.fixture
def fake_download(remote_archive: Path) -> Callable[[str, IO[bytes]], None]:
    """Provide a ``download_to(key, stream)`` that streams ``remote_archive``.

    Replaces: nothing.
    Kind: fake.
    Behaviour: writes the archive bytes into the given stream and counts calls in ``download_to.calls``.
    Not exercised: real network download.
    Scope: function.
    """

    def download_to(_key: str, stream: IO[bytes]) -> None:
        download_to.calls += 1  # type: ignore[attr-defined]
        stream.write(remote_archive.read_bytes())

    download_to.calls = 0  # type: ignore[attr-defined]
    return download_to
