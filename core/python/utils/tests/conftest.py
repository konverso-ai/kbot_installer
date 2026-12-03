"""Shared fixtures for the utils unit tests."""

import io
import logging
import sys
import tarfile
from pathlib import Path
from queue import Queue
from threading import Event
from unittest.mock import NonCallableMagicMock

import httpx
import pytest

from utils.work_in_progress import Settings


# --- async_api_client / streaming_reader / bundle / deps ---
@pytest.fixture
def make_tar_gz():
    """Provide a factory building a gzipped tar archive holding one file.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``make_tar_gz(content, name="hello.txt")`` returns the archive bytes.
    Not exercised: archives with several members, links or directories.
    Scope: function (cheap pure factory).
    """

    def build(content: bytes, name: str = "hello.txt") -> bytes:
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
            info = tarfile.TarInfo(name=name)
            info.size = len(content)
            tar.addfile(info, io.BytesIO(content))
        return buffer.getvalue()

    return build


@pytest.fixture
def make_http_client():
    """Provide a factory building an httpx async client served by an in-memory transport.

    Replaces: nothing (the client is injected, no patching).
    Kind: fake.
    Behaviour: ``make_http_client(responder)`` returns an ``httpx.AsyncClient`` whose
        every request is answered by ``responder(request)``; no socket is opened.
    Not exercised: real network, TLS, redirects, timeouts.
    Scope: function (the client holds per-test state).
    """

    def build(responder) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url="https://example.com",
            transport=httpx.MockTransport(responder),
        )

    return build


@pytest.fixture
def fake_http(mocker):
    """Route every ``httpx.AsyncClient`` built by ``utils.async_api_client`` to an in-memory transport.

    Replaces: utils.async_api_client.httpx.AsyncClient.
    Kind: fake.
    Behaviour: ``fake_http(responder)`` installs the patch, answers each request with
        ``responder(request)`` and returns the list of requests received, in order.
    Not exercised: real network, TLS, connection pooling.
    Scope: function (patch undone after each test).
    """

    def install(responder) -> list[httpx.Request]:
        requests: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return responder(request)

        class _InMemoryAsyncClient(httpx.AsyncClient):
            def __init__(self, *args, **kwargs):
                kwargs["transport"] = httpx.MockTransport(handler)
                super().__init__(*args, **kwargs)

        mocker.patch("utils.async_api_client.httpx.AsyncClient", _InMemoryAsyncClient)
        return requests

    return install


@pytest.fixture
def make_stream_state():
    """Provide a factory for the shared state of a streamed download.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``make_stream_state(payload=None, chunk_size=64, complete=True, error=None)``
        returns ``(queue, download_complete, download_error)``; the queue holds
        ``payload`` cut in chunks then the ``None`` sentinel when ``payload`` is given.
    Not exercised: a producer running concurrently with the reader.
    Scope: function (queue and event are mutable).
    """

    def build(
        payload: bytes | None = None,
        chunk_size: int = 64,
        complete: bool = True,
        error: BaseException | None = None,
    ):
        data_queue: Queue = Queue()
        if payload is not None:
            for offset in range(0, len(payload), chunk_size):
                data_queue.put(payload[offset : offset + chunk_size])
            data_queue.put(None)
        download_complete = Event()
        if complete:
            download_complete.set()
        return data_queue, download_complete, [error]

    return build


@pytest.fixture
def mock_bundle_writer(mocker):
    """Mock the writer factory used by ``utils.bundle``.

    Replaces: utils.bundle.add_writer.
    Kind: mock.
    Behaviour: ``add_writer`` returns a writer whose ``write`` does nothing; calls are recorded.
    Not exercised: writing a file on disk.
    Scope: function (patch undone after each test).
    """
    return mocker.patch("utils.bundle.add_writer", autospec=True)


@pytest.fixture
def fake_product_catalog(mocker):
    """Provide a factory replacing ``Product`` in ``utils.deps`` with an in-memory catalog.

    Replaces: utils.deps.Product.
    Kind: fake.
    Behaviour: ``fake_product_catalog({"A": ["B"], "B": []})`` maps a product name
        to its parents; ``Product.from_xml_file(<dir>/<name>/description.xml)`` returns
        an object with ``name`` and ``to_json() -> {"name": name, "parents": [...]}``.
    Not exercised: parsing real description.xml files.
    Scope: function (patch undone after each test).
    """

    def install(catalog: dict[str, list[str]]):
        def from_xml_file(path):
            name = Path(path).parent.name
            product = NonCallableMagicMock(spec_set=["name", "to_json"])
            product.name = name
            product.to_json.return_value = {"name": name, "parents": list(catalog[name])}
            return product

        mock_product = mocker.patch("utils.deps.Product", autospec=True)
        mock_product.from_xml_file.side_effect = from_xml_file
        return mock_product

    return install


# --- Logger ---
class _RecordingHandler(logging.Handler):
    """Collect emitted records instead of writing them anywhere."""

    def __init__(self) -> None:
        super().__init__()
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


@pytest.fixture
def fake_recording_handler() -> _RecordingHandler:
    """In-memory logging handler keeping every emitted record.

    Replaces: nothing.
    Kind: fake.
    Behaviour: `emit` appends the record to `records`; nothing is written anywhere.
    Not exercised: real handler output (stream, file, rotation) and formatting.
    Scope: function (holds per-test mutable state).
    """
    return _RecordingHandler()


@pytest.fixture
def fake_kbot_logger(fake_recording_handler: _RecordingHandler) -> logging.Logger:
    """Standalone KbotLogger at DEBUG level recording into `fake_recording_handler`.

    Replaces: nothing.
    Kind: fake.
    Behaviour: a real `KbotLogger` (not the shared 'kbot' singleton), non propagating, whose only handler is
    `fake_recording_handler`.
    Not exercised: the stdout/file handlers built by `build_handler`.
    Scope: function (holds per-test mutable state).
    """
    from utils.Logger import KbotLogger

    instance = KbotLogger("test.kbot_logger")
    instance.propagate = False
    instance.setLevel(logging.DEBUG)
    instance.addHandler(fake_recording_handler)
    return instance


@pytest.fixture
def fake_package_logger(fake_kbot_logger: logging.Logger) -> object:
    """Package logger 'storage' of `fake_kbot_logger`, with every level enabled.

    Replaces: nothing.
    Kind: fake.
    Behaviour: `KbotLogger.get_package_logger("storage")` after `setLevel(FINEST)`.
    Not exercised: the shared 'kbot' singleton.
    Scope: function (holds per-test mutable state).
    """
    from utils.Logger import FINEST

    fake_kbot_logger.setLevel(FINEST)
    return fake_kbot_logger.get_package_logger("storage")


@pytest.fixture
def fake_call_in_except():
    """Run a callable while an exception is being handled.

    Replaces: nothing.
    Kind: fake.
    Behaviour: returns `run(call)` which raises a ValueError, catches it and invokes `call()` inside the handler.
    Not exercised: exception handling of production code.
    Scope: function (stateless helper).
    """

    def run(call) -> None:
        try:
            raise ValueError("boom")
        except ValueError:
            call()

    return run


@pytest.fixture
def make_log_record():
    """Factory of `logging.LogRecord` objects.

    Replaces: nothing.
    Kind: data.
    Behaviour: `make(pathname, name="kbot", level=logging.INFO, package="storage")` builds a record, tagged with
    `package` unless it is None.
    Not exercised: records produced by real loggers.
    Scope: function (stateless factory).
    """

    def make(pathname: str, name: str = "kbot", level: int = logging.INFO, package: str | None = "storage"):
        record = logging.LogRecord(name, level, pathname, 10, "hello", (), None, func="do_thing")
        if package is not None:
            record.package = package
        return record

    return make


@pytest.fixture
def stub_kprocess(mocker, monkeypatch: pytest.MonkeyPatch):
    """Fake kbot `kprocess` module naming the instance 'kbot2'.

    Replaces: sys.modules['kprocess'].
    Kind: stub.
    Behaviour: `get_instance_name()` returns "kbot2".
    Not exercised: the real kbot kprocess module (only shipped inside a kbot workarea).
    Scope: function (sys.modules is restored by monkeypatch).
    """
    module = mocker.NonCallableMagicMock(spec_set=["get_instance_name"])
    module.get_instance_name.return_value = "kbot2"
    monkeypatch.setitem(sys.modules, "kprocess", module)
    return module


@pytest.fixture
def stub_no_kprocess(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make `import kprocess` fail with ImportError.

    Replaces: sys.modules['kprocess'].
    Kind: stub.
    Behaviour: the module entry is None so any import raises ImportError.
    Not exercised: the real kbot kprocess module.
    Scope: function (sys.modules is restored by monkeypatch).
    """
    monkeypatch.setitem(sys.modules, "kprocess", None)


@pytest.fixture
def fake_kbot_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Temporary KBOT_HOME with a `logs` directory and isolated uvicorn loggers.

    Replaces: os.environ['KBOT_HOME'], handlers of the 'uvicorn' and 'uvicorn.access' loggers.
    Kind: fake.
    Behaviour: KBOT_HOME points to `tmp_path`, which contains an empty `logs` directory; the uvicorn loggers start
    without handlers and get theirs restored at teardown.
    Not exercised: a real kbot workarea.
    Scope: function (tmp_path and monkeypatch are per test).
    """
    (tmp_path / "logs").mkdir()
    monkeypatch.setenv("KBOT_HOME", str(tmp_path))
    for name in ("uvicorn", "uvicorn.access"):
        monkeypatch.setattr(logging.getLogger(name), "handlers", [])
    return tmp_path


@pytest.fixture
def restore_kbot_singleton() -> dict[str, int]:
    """Snapshot of the shared 'kbot' singleton's per-package filters, restored at teardown.

    Replaces: nothing (state of utils.Logger.logger is restored afterwards).
    Kind: fake.
    Behaviour: yields a copy of the filters taken before the test; handlers and filters are put back afterwards.
    Not exercised: nothing hidden, only isolates mutations of the shared singleton.
    Scope: function (the singleton is process-wide mutable state).
    """
    from utils.Logger import logger

    original_handlers = list(logger.handlers)
    filters = logger._KbotLogger__filters  # noqa: SLF001
    original_filters = dict(filters)
    yield original_filters
    logger.handlers = original_handlers
    filters.clear()
    filters.update(original_filters)


@pytest.fixture
def active_span() -> tuple[str, str]:
    """A fixed OpenTelemetry span made current for the test; yields its (trace_id, span_id) as hex.

    Replaces: nothing (uses the real opentelemetry-api context; skipped when it is not installed).
    Kind: data.
    Behaviour: `opentelemetry.trace.get_current_span()` returns a valid non-recording span until teardown.
    Not exercised: the SDK (tracer provider, exporters); kbot tracing init.
    Scope: function (the current context is detached at teardown).
    """
    otel_trace = pytest.importorskip("opentelemetry.trace")
    ctx = otel_trace.SpanContext(
        trace_id=0x0AF7651916CD43DD8448EB211C80319C,
        span_id=0x00F067AA0BA902B7,
        is_remote=False,
        trace_flags=otel_trace.TraceFlags(1),
    )
    with otel_trace.use_span(otel_trace.NonRecordingSpan(ctx)):
        yield "0af7651916cd43dd8448eb211c80319c", "00f067aa0ba902b7"


@pytest.fixture
def kbot_tracing_on(monkeypatch: pytest.MonkeyPatch, active_span: tuple[str, str]) -> tuple[str, str]:
    """Kbot tracing on, as kbot's `utils.tracing.init()` leaves the logger; yields `active_span`'s ids.

    Replaces: `KbotLogger.otel_trace` (restored at teardown).
    Kind: data.
    Behaviour: `KbotLogger.otel_trace` is the real `opentelemetry.trace` module, with `active_span` current.
    Not exercised: kbot's tracing module itself.
    Scope: function.
    """
    from utils.Logger import KbotLogger

    monkeypatch.setattr(KbotLogger, "otel_trace", sys.modules["opentelemetry.trace"], raising=False)
    return active_span


# --- work_in_progress ---


@pytest.fixture
def make_settings() -> Settings:
    """Settings holding 'port' (int 8080) and 'host' (str 'localhost').

    Replaces: nothing.
    Kind: data.
    Behaviour: built from a list of dicts through `Settings.model_validate`.
    Not exercised: other construction paths.
    Scope: function (mutable object).
    """
    return Settings.model_validate(
        [
            {"name": "port", "type": "int", "default": 8080},
            {"name": "host", "type": "str", "value": "localhost"},
        ]
    )
