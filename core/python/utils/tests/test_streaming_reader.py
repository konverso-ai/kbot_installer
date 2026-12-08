"""Tests for utils.streaming_reader module."""

from pathlib import Path
from queue import Empty, Queue
from threading import Event

import httpx
import pytest
from utils.streaming_reader import (
    StreamingReader,
    download_and_extract_tar_gz,
    extract_tar_gz_stream,
    stream_download_to_queue,
)
from utils.utils_for_unit_tests import compare


def _serve(content: bytes):
    return lambda _request: httpx.Response(200, content=content)


def _fail(code: int):
    return lambda _request: httpx.Response(code)


@pytest.mark.parametrize(
    ("payload", "chunk_size", "size", "expected"),
    [
        pytest.param(b"hello", 64, -1, b"hello", id="all"),
        pytest.param(b"abcdef", 64, 3, b"abc", id="partial"),
        pytest.param(b"abcd", 2, 4, b"abcd", id="spans-chunks"),
        pytest.param(b"", 64, -1, b"", id="empty-stream"),
    ],
)
def test_read_valid_returns_queued_bytes(make_stream_state, payload, chunk_size, size, expected) -> None:
    queue, complete, error = make_stream_state(payload, chunk_size)
    reader = StreamingReader(queue, complete, error, max_buffer_size=1024)

    assert compare("eq", reader.read(size), expected)


@pytest.mark.parametrize(
    ("first_size", "second_size", "expected"),
    [
        pytest.param(3, 3, b"def", id="partial-then-partial"),
        pytest.param(2, -1, b"cdef", id="partial-then-all"),
        pytest.param(6, 3, b"", id="exact-then-empty"),
    ],
)
def test_read_valid_continues_after_previous_read(make_stream_state, first_size, second_size, expected) -> None:
    queue, complete, error = make_stream_state(b"abcdef")
    reader = StreamingReader(queue, complete, error, max_buffer_size=1024)
    reader.read(first_size)

    assert compare("eq", reader.read(second_size), expected)


def test_read_valid_stops_at_max_buffer_size(make_stream_state) -> None:
    queue, complete, error = make_stream_state(b"abcdefgh", chunk_size=6)
    reader = StreamingReader(queue, complete, error, max_buffer_size=4)

    assert compare("eq", reader.read(), b"abcdef")


def test_read_valid_stops_when_download_complete_and_queue_empty(make_stream_state) -> None:
    reader = StreamingReader(*make_stream_state())

    assert compare("eq", reader.read(), b"")


def test_read_valid_waits_for_data_while_download_runs(mocker) -> None:
    mock_queue = mocker.create_autospec(Queue, instance=True, spec_set=True)
    mock_queue.get.side_effect = [Empty(), b"ab", None]
    reader = StreamingReader(mock_queue, Event(), [None])

    assert compare("eq", reader.read(), b"ab")


def test_read_valid_returns_data_even_when_download_failed(make_stream_state) -> None:
    reader = StreamingReader(*make_stream_state(b"x", error=RuntimeError("late")))

    assert compare("eq", reader.read(), b"x")


def test_read_invalid_raises_download_error_when_empty(make_stream_state) -> None:
    reader = StreamingReader(*make_stream_state(b"", error=ValueError("download failed")))

    with pytest.raises(ValueError, match="download failed"):
        reader.read()


def test_close_valid_returns_none(make_stream_state) -> None:
    reader = StreamingReader(*make_stream_state())

    assert compare("is", reader.close(), None)


def test_extracttargzstream_valid_extracts_chunked_archive(make_tar_gz, make_stream_state, tmp_path: Path) -> None:
    queue, complete, error = make_stream_state(make_tar_gz(b"hello"), chunk_size=64)

    extract_tar_gz_stream(queue, complete, error, tmp_path)

    assert compare("eq", (tmp_path / "hello.txt").read_bytes(), b"hello")


def test_extracttargzstream_invalid_raises_download_error(make_stream_state, tmp_path: Path) -> None:
    queue, complete, error = make_stream_state(b"", error=RuntimeError("network error"))

    with pytest.raises(RuntimeError, match="network error"):
        extract_tar_gz_stream(queue, complete, error, tmp_path)


def test_extracttargzstream_invalid_raises_error_recorded_after_full_archive(
    make_tar_gz, make_stream_state, tmp_path: Path
) -> None:
    queue, complete, error = make_stream_state(make_tar_gz(b"hello"), error=RuntimeError("late failure"))

    with pytest.raises(RuntimeError, match="late failure"):
        extract_tar_gz_stream(queue, complete, error, tmp_path)


@pytest.mark.asyncio
async def test_streamdownloadtoqueue_valid_fills_queue(make_http_client, make_stream_state) -> None:
    queue, complete, error = make_stream_state()

    async with make_http_client(_serve(b"chunk-data")) as client:
        await stream_download_to_queue(client, "file.bin", queue, complete, error, chunk_size=4)

    assert compare("eq", b"".join(iter(queue.get, None)), b"chunk-data")


@pytest.mark.asyncio
async def test_streamdownloadtoqueue_valid_marks_complete_without_error(make_http_client, make_stream_state) -> None:
    queue, complete, error = make_stream_state(complete=False)

    async with make_http_client(_serve(b"chunk-data")) as client:
        await stream_download_to_queue(client, "file.bin", queue, complete, error)

    assert compare("eq", (complete.is_set(), error[0]), (True, None))


@pytest.mark.asyncio
async def test_streamdownloadtoqueue_invalid_records_http_error(make_http_client, make_stream_state) -> None:
    queue, complete, error = make_stream_state(complete=False)

    async with make_http_client(_fail(404)) as client:
        await stream_download_to_queue(client, "missing.bin", queue, complete, error)

    assert compare("eq", type(error[0]), httpx.HTTPStatusError)


@pytest.mark.asyncio
async def test_streamdownloadtoqueue_invalid_marks_complete_and_terminates_queue(
    make_http_client, make_stream_state
) -> None:
    queue, complete, error = make_stream_state(complete=False)

    async with make_http_client(_fail(404)) as client:
        await stream_download_to_queue(client, "missing.bin", queue, complete, error)

    assert compare("eq", (complete.is_set(), queue.get()), (True, None))


@pytest.mark.asyncio
async def test_downloadandextracttargz_valid_extracts_streamed_archive(
    make_http_client, make_tar_gz, tmp_path: Path
) -> None:
    async with make_http_client(_serve(make_tar_gz(b"streamed", name="streamed.txt"))) as client:
        await download_and_extract_tar_gz(client, "archives/pkg.tar.gz", tmp_path, chunk_size=64)

    assert compare("eq", (tmp_path / "streamed.txt").read_bytes(), b"streamed")


@pytest.mark.asyncio
async def test_downloadandextracttargz_valid_creates_target_dir(make_http_client, make_tar_gz, tmp_path: Path) -> None:
    target_dir = tmp_path / "deep" / "target"

    async with make_http_client(_serve(make_tar_gz(b"streamed"))) as client:
        await download_and_extract_tar_gz(client, "archives/pkg.tar.gz", target_dir)

    assert compare("is", (target_dir / "hello.txt").is_file(), True)


@pytest.mark.asyncio
async def test_downloadandextracttargz_invalid_raises_http_error(make_http_client, tmp_path: Path) -> None:
    async with make_http_client(_fail(404)) as client:
        with pytest.raises(httpx.HTTPStatusError):
            await download_and_extract_tar_gz(client, "archives/missing.tar.gz", tmp_path)
