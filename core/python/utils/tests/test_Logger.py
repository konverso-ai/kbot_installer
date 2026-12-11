"""Tests for utils.Logger module."""

import json
import logging
import sys
from contextlib import suppress
from pathlib import Path

import pytest

from errors.kb11111 import KB11111
from errors.llm00001 import LLM00001
from utils.Logger import (
    FINE,
    FINEST,
    DataDogFormatter,
    KbotFormatter,
    KbotLogEntry,
    KbotLogger,
    NormalizeLevel,
    UpdateLevel,
    UpdateSupportedPackages,
    levels,
    logger,
    mylogger,
    name_to_level,
    normalize_level,
    update_level,
    update_supported_packages,
)
from utils.utils_for_unit_tests import compare

# --- level tables and normalize_level ---


@pytest.mark.parametrize(
    ("raw", "expected"),
    [(-5, 0), (0, 0), (3, 3), (5, 5), (10, 5)],
)
def test_normalizelevel_valid_clamps_to_range(raw: int, expected: int) -> None:
    assert compare("eq", normalize_level(raw), expected)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [(-1, 0), (2, 2), (9, 5)],
)
def test_normalizelevel_valid_camelcase_alias_delegates(raw: int, expected: int) -> None:
    assert compare("eq", NormalizeLevel(raw), expected)


@pytest.mark.parametrize(
    ("key", "expected"),
    [(0, logging.CRITICAL), (1, logging.WARNING), (2, logging.INFO), (3, logging.DEBUG), (4, FINE), (5, FINEST)],
)
def test_levels_valid_maps_scale_to_stdlib_constants(key: int, expected: int) -> None:
    assert compare("eq", levels[key], expected)


@pytest.mark.parametrize(
    ("name", "expected"),
    [("error", 0), ("warning", 1), ("info", 2), ("debug", 3), ("fine", 4), ("finest", 5)],
)
def test_nametolevel_valid_maps_names_to_scale(name: str, expected: int) -> None:
    assert compare("eq", name_to_level[name], expected)


@pytest.mark.parametrize(("level", "expected"), [(FINE, "FINE"), (FINEST, "FINEST")])
def test_customlevels_valid_registered_with_logging(level: int, expected: str) -> None:
    assert compare("eq", logging.getLevelName(level), expected)


# --- KbotLogger filtering ---


@pytest.mark.parametrize(("level", "expected"), [(logging.ERROR, True), (logging.INFO, False)])
def test_isenabledfor_valid_default_bucket(fake_kbot_logger: KbotLogger, level: int, expected: bool) -> None:
    fake_kbot_logger.setLevel(logging.WARNING)

    assert compare("eq", fake_kbot_logger.isEnabledFor(level), expected)


@pytest.mark.parametrize(("package", "expected"), [("storage", True), ("other", False)])
def test_isenabledfor_valid_per_package_override(fake_kbot_logger: KbotLogger, package: str, expected: bool) -> None:
    fake_kbot_logger.setLevel(logging.WARNING)
    fake_kbot_logger.add_package("storage", logging.DEBUG)

    assert compare("eq", fake_kbot_logger.isEnabledFor(logging.DEBUG, package), expected)


def test_isenabledfor_valid_unregistered_package_falls_back_to_all(fake_kbot_logger: KbotLogger) -> None:
    fake_kbot_logger.setLevel(logging.ERROR)

    assert compare("eq", fake_kbot_logger.isEnabledFor(logging.WARNING, "unregistered"), False)


@pytest.mark.parametrize(("level", "expected"), [(logging.CRITICAL, True), (logging.WARNING, False)])
def test_addpackage_valid_overwrites_existing_level(fake_kbot_logger: KbotLogger, level: int, expected: bool) -> None:
    fake_kbot_logger.add_package("storage", logging.DEBUG)
    fake_kbot_logger.add_package("storage", logging.ERROR)

    assert compare("eq", fake_kbot_logger.isEnabledFor(level, "storage"), expected)


def test_addpackage_valid_camelcase_alias_delegates(fake_kbot_logger: KbotLogger) -> None:
    fake_kbot_logger.setLevel(logging.ERROR)
    fake_kbot_logger.addPackage("storage", logging.DEBUG)

    assert compare("eq", fake_kbot_logger.isEnabledFor(logging.DEBUG, "storage"), True)


def test_rempackage_valid_removes_override(fake_kbot_logger: KbotLogger) -> None:
    fake_kbot_logger.setLevel(logging.ERROR)
    fake_kbot_logger.add_package("storage", logging.DEBUG)

    fake_kbot_logger.rem_package("storage")

    assert compare("eq", fake_kbot_logger.isEnabledFor(logging.DEBUG, "storage"), False)


def test_rempackage_valid_camelcase_alias_delegates(fake_kbot_logger: KbotLogger) -> None:
    fake_kbot_logger.setLevel(logging.ERROR)
    fake_kbot_logger.add_package("storage", logging.DEBUG)

    fake_kbot_logger.remPackage("storage")

    assert compare("eq", fake_kbot_logger.isEnabledFor(logging.DEBUG, "storage"), False)


def test_rempackage_valid_protects_all_bucket(fake_kbot_logger: KbotLogger) -> None:
    fake_kbot_logger.setLevel(logging.DEBUG)

    fake_kbot_logger.rem_package("all")

    assert compare("eq", fake_kbot_logger.isEnabledFor(logging.DEBUG), True)


def test_rempackage_valid_noop_for_unregistered_package(fake_kbot_logger: KbotLogger) -> None:
    assert compare("is", fake_kbot_logger.rem_package("never-added"), None)


# --- KbotLogger level methods ---


def test_debug_valid_emits_when_enabled(fake_kbot_logger: KbotLogger, fake_recording_handler) -> None:
    fake_kbot_logger.debug("hello %s", "world")

    record = fake_recording_handler.records[0]
    assert compare("eq", (record.getMessage(), record.levelno, record.package), ("hello world", logging.DEBUG, ""))


def test_debug_valid_suppressed_when_disabled(fake_kbot_logger: KbotLogger, fake_recording_handler) -> None:
    fake_kbot_logger.setLevel(logging.WARNING)

    fake_kbot_logger.debug("hidden")

    assert compare("eq", fake_recording_handler.records, [])


@pytest.mark.parametrize(("package", "expected"), [("storage", ["storage"]), ("other", [])])
def test_debug_valid_package_kwarg_selects_override(
    fake_kbot_logger: KbotLogger, fake_recording_handler, package: str, expected: list[str]
) -> None:
    fake_kbot_logger.setLevel(logging.ERROR)
    fake_kbot_logger.add_package("storage", logging.DEBUG)

    fake_kbot_logger.debug("scoped", package=package)

    assert compare("eq", [r.package for r in fake_recording_handler.records], expected)


@pytest.mark.parametrize(
    ("method_name", "level", "expected"),
    [
        ("fine", FINE, [FINE]),
        ("fine", logging.DEBUG, []),
        ("finest", FINEST, [FINEST]),
        ("finest", logging.DEBUG, []),
        ("debug", logging.DEBUG, [logging.DEBUG]),
        ("info", logging.DEBUG, [logging.INFO]),
        ("warning", logging.DEBUG, [logging.WARNING]),
        ("error", logging.DEBUG, [logging.ERROR]),
        ("critical", logging.DEBUG, [logging.CRITICAL]),
    ],
)
def test_levelmethods_valid_emit_at_their_level_when_enabled(
    fake_kbot_logger: KbotLogger,
    fake_recording_handler,
    method_name: str,
    level: int,
    expected: list[int],
) -> None:
    fake_kbot_logger.setLevel(level)

    getattr(fake_kbot_logger, method_name)("message")

    assert compare("eq", [r.levelno for r in fake_recording_handler.records], expected)


def test_warn_invalid_deprecated_alias_warns(fake_kbot_logger: KbotLogger) -> None:
    with pytest.warns(DeprecationWarning):
        fake_kbot_logger.warn("deprecated path")


@pytest.mark.filterwarnings("ignore::DeprecationWarning")
def test_warn_valid_still_emits_warning_record(fake_kbot_logger: KbotLogger, fake_recording_handler) -> None:
    fake_kbot_logger.warn("deprecated path")

    assert compare("eq", [r.levelno for r in fake_recording_handler.records], [logging.WARNING])


def test_exception_valid_captures_exc_info_by_default(
    fake_kbot_logger: KbotLogger, fake_recording_handler, fake_call_in_except
) -> None:
    fake_call_in_except(lambda: fake_kbot_logger.exception("failed"))

    record = fake_recording_handler.records[0]
    assert compare("eq", (record.levelno, record.exc_info[0]), (logging.ERROR, ValueError))


def test_exception_valid_respects_explicit_exc_info(fake_kbot_logger: KbotLogger, fake_recording_handler) -> None:
    fake_kbot_logger.exception("failed", exc_info=False)

    assert compare("eq", fake_recording_handler.records[0].exc_info, False)


# --- KbotLogger.findCaller ---


def test_findcaller_valid_reports_direct_call_site(fake_kbot_logger: KbotLogger, fake_recording_handler) -> None:
    fake_kbot_logger.debug("direct")

    record = fake_recording_handler.records[0]
    assert compare(
        "eq",
        (record.funcName, Path(record.pathname).name),
        ("test_findcaller_valid_reports_direct_call_site", "test_Logger.py"),
    )


def test_findcaller_valid_reports_call_site_through_package_wrapper(
    fake_kbot_logger: KbotLogger, fake_recording_handler
) -> None:
    fake_kbot_logger.get_package_logger("probe").debug("via wrapper")

    assert compare(
        "eq",
        fake_recording_handler.records[0].funcName,
        "test_findcaller_valid_reports_call_site_through_package_wrapper",
    )


def test_findcaller_valid_reports_call_site_for_exception_hop(
    fake_kbot_logger: KbotLogger, fake_recording_handler
) -> None:
    fake_kbot_logger.exception("caught", exc_info=False)

    assert compare(
        "eq",
        fake_recording_handler.records[0].funcName,
        "test_findcaller_valid_reports_call_site_for_exception_hop",
    )


@pytest.mark.filterwarnings("ignore::DeprecationWarning")
def test_findcaller_valid_reports_call_site_for_warn_hop(fake_kbot_logger: KbotLogger, fake_recording_handler) -> None:
    fake_kbot_logger.warn("deprecated")

    assert compare(
        "eq", fake_recording_handler.records[0].funcName, "test_findcaller_valid_reports_call_site_for_warn_hop"
    )


def test_findcaller_valid_includes_stack_info_when_requested(
    fake_kbot_logger: KbotLogger, fake_recording_handler
) -> None:
    fake_kbot_logger.debug("with stack", stack_info=True)

    assert compare("is_not", fake_recording_handler.records[0].stack_info, None)


def test_findcaller_valid_omits_stack_info_by_default(fake_kbot_logger: KbotLogger, fake_recording_handler) -> None:
    fake_kbot_logger.debug("no stack")

    assert compare("is", fake_recording_handler.records[0].stack_info, None)


# --- KbotLogger package registry ---


def test_getpackagelogger_valid_returns_cached_instance(fake_kbot_logger: KbotLogger) -> None:
    first = fake_kbot_logger.get_package_logger("storage")
    second = fake_kbot_logger.get_package_logger("storage")

    assert compare("is", first, second)


def test_getpackagelogger_valid_returns_distinct_instances_per_name(fake_kbot_logger: KbotLogger) -> None:
    storage_logger = fake_kbot_logger.get_package_logger("storage")
    git_logger = fake_kbot_logger.get_package_logger("git")

    assert compare("is_not", storage_logger, git_logger)


def test_getpackagelogger_valid_camelcase_alias_delegates(fake_kbot_logger: KbotLogger) -> None:
    assert compare(
        "is", fake_kbot_logger.getPackageLogger("storage"), fake_kbot_logger.get_package_logger("storage")
    )


def test_packages_valid_lists_registered_names(fake_kbot_logger: KbotLogger) -> None:
    fake_kbot_logger.get_package_logger("storage")
    fake_kbot_logger.get_package_logger("git")

    assert compare("eq", set(fake_kbot_logger.packages), {"storage", "git"})


# --- KbotLogger.build_handler ---


def test_buildhandler_valid_getproduct_uses_nullhandler(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["GetProduct.py"])
    instance = KbotLogger("test.buildhandler.getproduct")

    instance.build_handler(logging.WARNING)

    assert compare("eq", [type(h) for h in instance.handlers], [logging.NullHandler])


def test_buildhandler_valid_default_uses_stream_handler(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["some_script.py"])
    instance = KbotLogger("test.buildhandler.default")

    instance.build_handler(logging.WARNING)

    assert compare(
        "eq", [(type(h), type(h.formatter)) for h in instance.handlers], [(logging.StreamHandler, KbotFormatter)]
    )


def test_buildhandler_valid_package_override_more_verbose_than_global_is_emitted(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["some_script.py"])
    instance = KbotLogger("test.buildhandler.override")
    instance.propagate = False
    instance.build_handler(logging.WARNING)
    instance.setLevel(logging.WARNING)
    instance.add_package("storage", logging.DEBUG)

    instance.debug("override visible", package="storage")
    instance.debug("global hidden")

    out = capsys.readouterr().out
    assert compare("eq", ("override visible" in out, "global hidden" in out), (True, False))


def test_buildhandler_valid_runbot_uses_kbot_and_datadog_formatters(
    monkeypatch: pytest.MonkeyPatch, fake_kbot_home: Path, stub_no_kprocess: None
) -> None:
    monkeypatch.setattr(sys, "argv", ["RunBot.py"])
    instance = KbotLogger("test.buildhandler.runbot")

    instance.build_handler(logging.ERROR)

    assert compare("eq", sorted(type(h.formatter).__name__ for h in instance.handlers), ["DataDogFormatter", "KbotFormatter"])


@pytest.mark.parametrize("filename", ["runbot.log", "runbot.json"])
def test_buildhandler_valid_runbot_names_files_after_script_without_kprocess(
    monkeypatch: pytest.MonkeyPatch, fake_kbot_home: Path, stub_no_kprocess: None, filename: str
) -> None:
    monkeypatch.setattr(sys, "argv", ["/x/RunBot.py"])

    KbotLogger("test.buildhandler.runbot.files").build_handler(logging.ERROR)

    assert compare("eq", (fake_kbot_home / "logs" / filename).exists(), True)


@pytest.mark.parametrize("filename", ["kbot2.log", "kbot2.json"])
def test_buildhandler_valid_runbot_names_files_after_kprocess_instance(
    monkeypatch: pytest.MonkeyPatch, fake_kbot_home: Path, stub_kprocess, filename: str
) -> None:
    monkeypatch.setattr(sys, "argv", ["RunBot.py"])

    KbotLogger("test.buildhandler.runbot.kprocess").build_handler(logging.ERROR)

    assert compare("eq", (fake_kbot_home / "logs" / filename).exists(), True)


def test_buildhandler_valid_runbot_does_not_log_to_stdout(monkeypatch: pytest.MonkeyPatch, fake_kbot_home: Path, stub_kprocess) -> None:
    monkeypatch.setattr(sys, "argv", ["RunBot.py"])
    instance = KbotLogger("test.buildhandler.runbot.nostdout")

    instance.build_handler(logging.ERROR)

    assert compare("eq", [type(h) for h in instance.handlers], [logging.handlers.RotatingFileHandler] * 2)


@pytest.mark.parametrize("script", ["kbot-run", "uvicorn"])
def test_buildhandler_valid_container_entry_points_log_to_files_and_stdout(
    monkeypatch: pytest.MonkeyPatch,
    fake_kbot_home: Path,
    stub_kprocess,
    capsys: pytest.CaptureFixture[str],
    script: str,
) -> None:
    monkeypatch.setattr(sys, "argv", [f"/app/.venv/bin/{script}", "--kpname", "core1"])
    instance = KbotLogger(f"test.buildhandler.{script}")
    instance.propagate = False
    instance.build_handler(logging.WARNING)
    instance.setLevel(logging.WARNING)

    instance.warning("kbot line", package="storage")

    in_file = "kbot line" in (fake_kbot_home / "logs" / "kbot2.log").read_text()
    assert compare("eq", (in_file, "kbot line" in capsys.readouterr().out), (True, True))


def test_buildhandler_valid_uvicorn_loggers_write_to_files_only(
    monkeypatch: pytest.MonkeyPatch,
    fake_kbot_home: Path,
    stub_kprocess,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(sys, "argv", ["/app/.venv/bin/uvicorn"])
    access = logging.getLogger("uvicorn.access")
    monkeypatch.setattr(access, "propagate", False)
    monkeypatch.setattr(access, "level", logging.INFO)
    KbotLogger("test.buildhandler.uvicorn.access").build_handler(logging.WARNING)

    access.info('%s - "%s %s HTTP/%s" %d', "10.0.0.1:5000", "GET", "/api/x", "1.1", 200)

    content = (fake_kbot_home / "logs" / "kbot2.log").read_text()
    assert compare(
        "eq",
        (" - uvicorn.access - INFO - " in content, '"GET /api/x HTTP/1.1" 200' in content, "/api/x" in capsys.readouterr().out),
        (True, True, False),
    )


def test_buildhandler_valid_camelcase_alias_delegates(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["some_script.py"])
    instance = KbotLogger("test.buildhandler.alias")

    instance.buildHandler(logging.WARNING, "/ignored/path.log")

    assert compare("eq", [type(h) for h in instance.handlers], [logging.StreamHandler])


# --- KbotLogEntry ---


def test_kbotlogentry_valid_starts_with_one_occurrence(mocker) -> None:
    mocker.patch("utils.Logger.time", autospec=True).time.return_value = 123.5

    entry = KbotLogEntry("message")

    assert compare("eq", (entry.message, entry.ts, entry.count), ("message", 123.5, 1))


def test_kbotlogentry_valid_increase_counts_recurrence() -> None:
    entry = KbotLogEntry("message")

    entry.increase()

    assert compare("eq", entry.count, 2)


# --- KbotPackageLogger ---


def test_packagelogger_valid_debug_tags_record_with_package_name(fake_package_logger, fake_recording_handler) -> None:
    fake_package_logger.debug("scoped message")

    assert compare("eq", fake_recording_handler.records[0].package, "storage")


@pytest.mark.parametrize(
    ("method_name", "expected_level"),
    [
        ("fine", FINE),
        ("finest", FINEST),
        ("debug", logging.DEBUG),
        ("info", logging.INFO),
        ("warning", logging.WARNING),
        ("error", logging.ERROR),
        ("critical", logging.CRITICAL),
    ],
)
def test_packagelogger_valid_level_methods_forward_to_logger(
    fake_package_logger, fake_recording_handler, method_name: str, expected_level: int
) -> None:
    getattr(fake_package_logger, method_name)("msg")

    assert compare("eq", fake_recording_handler.records[0].levelno, expected_level)


def test_packagelogger_invalid_warn_alias_warns(fake_package_logger) -> None:
    with pytest.warns(DeprecationWarning):
        fake_package_logger.warn("deprecated")


@pytest.mark.filterwarnings("ignore::DeprecationWarning")
def test_packagelogger_valid_warn_forwards_as_warning(fake_package_logger, fake_recording_handler) -> None:
    fake_package_logger.warn("deprecated")

    assert compare("eq", fake_recording_handler.records[0].levelno, logging.WARNING)


def test_packagelogger_valid_exception_forwards_with_exc_info(
    fake_package_logger, fake_recording_handler, fake_call_in_except
) -> None:
    fake_call_in_except(lambda: fake_package_logger.exception("caught"))

    assert compare("eq", fake_recording_handler.records[0].exc_info[0], ValueError)


@pytest.mark.parametrize(("level", "expected"), [(logging.DEBUG, True), (logging.DEBUG - 1, False)])
def test_packagelogger_valid_isenabledfor_uses_package_level(
    fake_kbot_logger: KbotLogger, level: int, expected: bool
) -> None:
    fake_kbot_logger.setLevel(logging.WARNING)
    fake_kbot_logger.add_package("storage", logging.DEBUG)

    assert compare("eq", fake_kbot_logger.get_package_logger("storage").isEnabledFor(level), expected)


def test_packagelogger_valid_isenabledfor_falls_back_for_unregistered_package(fake_kbot_logger: KbotLogger) -> None:
    fake_kbot_logger.setLevel(logging.WARNING)

    assert compare("eq", fake_kbot_logger.get_package_logger("other").isEnabledFor(logging.DEBUG), False)


def test_packagelogger_valid_log_uses_errorcode_level_and_message(fake_package_logger, fake_recording_handler) -> None:
    error = LLM00001()

    fake_package_logger.log(error)

    record = fake_recording_handler.records[0]
    assert compare("eq", (record.levelname, record.getMessage()), ("DEBUG", error.message))


def test_packagelogger_valid_log_overrides_message_and_level(fake_package_logger, fake_recording_handler) -> None:
    fake_package_logger.log(KB11111(), message="custom", level="error")

    record = fake_recording_handler.records[0]
    assert compare("eq", (record.levelname, record.getMessage()), ("ERROR", "custom"))


def test_packagelogger_invalid_log_and_raise_raises_the_error(fake_package_logger) -> None:
    with pytest.raises(KB11111):
        fake_package_logger.log_and_raise(KB11111())


def test_packagelogger_valid_log_and_raise_logs_before_raising(fake_package_logger, fake_recording_handler) -> None:
    with suppress(KB11111):
        fake_package_logger.log_and_raise(KB11111())

    assert compare("eq", len(fake_recording_handler.records), 1)


def test_packagelogger_valid_onetime_logs_first_occurrence_only(fake_package_logger, fake_recording_handler) -> None:
    fake_package_logger.one_time("warning", "Deprecated call %s", "foo")
    fake_package_logger.one_time("warning", "Deprecated call %s", "foo")
    fake_package_logger.one_time("warning", "Deprecated call %s", "foo")

    assert compare("eq", len(fake_recording_handler.records), 1)


def test_packagelogger_valid_onetime_counts_repeats(fake_package_logger) -> None:
    fake_package_logger.one_time("warning", "Deprecated call %s", "foo")
    fake_package_logger.one_time("warning", "Deprecated call %s", "foo")
    fake_package_logger.one_time("warning", "Deprecated call %s", "foo")

    assert compare("eq", fake_package_logger.ONE_TIME_MESSAGES[hash("Deprecated call foo")].count, 3)


def test_packagelogger_valid_onetime_distinct_messages_each_log_once(
    fake_package_logger, fake_recording_handler
) -> None:
    fake_package_logger.one_time("warning", "message one")
    fake_package_logger.one_time("warning", "message two")

    assert compare("eq", len(fake_recording_handler.records), 2)


def test_packagelogger_valid_onetime_camelcase_alias_shares_deduplication(
    fake_package_logger, fake_recording_handler
) -> None:
    fake_package_logger.oneTime("warning", "Deprecated call %s", "foo")
    fake_package_logger.one_time("warning", "Deprecated call %s", "foo")

    assert compare("eq", len(fake_recording_handler.records), 1)


# --- KbotFormatter ---


@pytest.mark.parametrize(
    ("pathname", "expected"),
    [
        ("/repo/service/nexus_service.py", "nexus_service::do_thing(10) - storage - INFO"),
        ("/repo/service/__init__.py", "service.__init__::do_thing(10) - storage - INFO"),
    ],
)
def test_kbotformatter_valid_format_names_module(make_log_record, pathname: str, expected: str) -> None:
    formatted = KbotFormatter().format(make_log_record(pathname))

    assert compare("in", expected, formatted)


def test_kbotformatter_valid_format_record_without_package_uses_logger_name(make_log_record) -> None:
    record = make_log_record("/x/h11_impl.py", name="uvicorn.error", level=logging.WARNING, package=None)

    assert compare("in", " - uvicorn.error - WARNING - ", KbotFormatter().format(record))


@pytest.mark.parametrize(
    ("context", "expected"),
    [
        pytest.param(
            {"conversation_uuid": "c0ffee00-0000-4000-8000-000000000001", "topic_id": 7},
            " - MainThread - conversation=c0ffee00-0000-4000-8000-000000000001 topic=7 - hello",
            id="in-a-topic",
        ),
        pytest.param(
            {"conversation_uuid": "c0ffee00-0000-4000-8000-000000000001", "topic_id": None},
            " - MainThread - conversation=c0ffee00-0000-4000-8000-000000000001 - hello",
            id="outside-a-topic",
        ),
        pytest.param({"conversation_uuid": None, "topic_id": None}, " - MainThread - hello", id="outside-a-dialog"),
        pytest.param({}, " - MainThread - hello", id="another-logger"),
    ],
)
def test_kbotformatter_valid_format_tags_the_conversation(make_log_record, context: dict, expected: str) -> None:
    record = make_log_record("/repo/dialog/Dialog.py")
    record.__dict__.update(context)

    assert compare("in", expected, KbotFormatter().format(record))


# --- DataDogFormatter ---


@pytest.mark.parametrize(
    ("key", "expected"),
    [("level", "WARNING"), ("kmodule", "nexus_service"), ("package", "storage"), ("message", "hello")],
)
def test_datadogformatter_valid_format_fields(make_log_record, key: str, expected: str) -> None:
    record = make_log_record("/repo/service/nexus_service.py", level=logging.WARNING)

    assert compare("eq", json.loads(DataDogFormatter().format(record))[key], expected)


def test_datadogformatter_valid_format_expands_init_module(make_log_record) -> None:
    record = make_log_record("/repo/service/__init__.py")

    assert compare("eq", json.loads(DataDogFormatter().format(record))["kmodule"], "service.__init__")


def test_datadogformatter_valid_format_injects_timestamp(mocker, make_log_record) -> None:
    mocker.patch("utils.Logger.dt", autospec=True).datetime.now.return_value.strftime.return_value = "2026-01-01T00:00:00.000000Z"

    payload = json.loads(DataDogFormatter().format(make_log_record("/repo/service/nexus_service.py")))

    assert compare("eq", payload["timestamp"], "2026-01-01T00:00:00.000000Z")


# --- trace ids (active OpenTelemetry span) ---


def test_log_valid_json_carries_trace_ids_inside_span(fake_kbot_logger, fake_recording_handler, kbot_tracing_on) -> None:
    fake_kbot_logger.info("hello")

    payload = json.loads(DataDogFormatter().format(fake_recording_handler.records[0]))

    assert compare("eq", (payload["trace_id"], payload["span_id"]), kbot_tracing_on)


def test_log_valid_text_carries_trace_ids_inside_span(fake_kbot_logger, fake_recording_handler, kbot_tracing_on) -> None:
    fake_kbot_logger.info("hello")

    formatted = KbotFormatter().format(fake_recording_handler.records[0])

    assert compare("in", f" - trace_id={kbot_tracing_on[0]} span_id={kbot_tracing_on[1]} - hello", formatted)


@pytest.mark.parametrize("formatter", [KbotFormatter, DataDogFormatter])
def test_log_valid_omits_ids_outside_span(fake_kbot_logger, fake_recording_handler, formatter) -> None:
    fake_kbot_logger.info("hello")

    assert compare("not_in", "trace_id", formatter().format(fake_recording_handler.records[0]))


@pytest.mark.usefixtures("active_span")
def test_log_valid_omits_ids_of_other_libraries_spans(fake_kbot_logger, fake_recording_handler) -> None:
    # google-api-core and langsmith load opentelemetry whatever kbot's switch says: their spans are not kbot's.
    fake_kbot_logger.info("hello")

    assert compare("not_in", "trace_id", KbotFormatter().format(fake_recording_handler.records[0]))


# --- module-level singleton and runtime helpers ---


def test_module_valid_restores_default_logger_class() -> None:
    assert compare("eq", logging.getLoggerClass(), logging.Logger)


def test_module_valid_singleton_is_kbotlogger() -> None:
    assert compare("eq", type(logger), KbotLogger)


def test_module_valid_disables_propagation() -> None:
    assert compare("eq", logger.propagate, False)


def test_mylogger_valid_is_utils_package_logger() -> None:
    assert compare("eq", (mylogger.name, mylogger.logger), ("utils", logger))


def test_updatelevel_valid_sets_global_level(restore_kbot_singleton) -> None:
    update_level(1)

    assert compare("eq", logger.isEnabledFor(logging.DEBUG), False)


def test_updatelevel_valid_keeps_package_overrides(restore_kbot_singleton, fake_recording_handler) -> None:
    logger.addHandler(fake_recording_handler)
    update_supported_packages("add probe_pkg 5")

    update_level(1)
    logger.get_package_logger("probe_pkg").finest("override visible")
    logger.debug("global hidden")

    assert compare("eq", [r.getMessage() for r in fake_recording_handler.records], ["override visible"])


@pytest.mark.parametrize(("raw", "expected"), [(3, True), (99, True), (-3, False)])
def test_updatelevel_valid_camelcase_alias_delegates(restore_kbot_singleton, raw: int, expected: bool) -> None:
    UpdateLevel(raw)

    assert compare("eq", logger.isEnabledFor(logging.INFO), expected)


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("add probe_pkg 5", [True]),
        ("add probe_pkg 3", [False]),
        ("add probe_pkg 99", [True]),
    ],
)
def test_updatesupportedpackages_valid_add_sets_package_level(
    restore_kbot_singleton, command: str, expected: list[bool]
) -> None:
    update_supported_packages(command)

    assert compare("eq", [logger.isEnabledFor(FINEST, "probe_pkg")], expected)


def test_updatesupportedpackages_valid_add_handles_several_packages(restore_kbot_singleton) -> None:
    update_supported_packages("add probe_a,probe_b 5")

    assert compare("eq", [logger.isEnabledFor(FINEST, p) for p in ("probe_a", "probe_b")], [True, True])


def test_updatesupportedpackages_valid_rem_clears_package_level(restore_kbot_singleton) -> None:
    update_supported_packages("add probe_pkg 5")

    update_supported_packages("rem probe_pkg")

    assert compare("eq", logger.isEnabledFor(FINEST, "probe_pkg"), False)


def test_updatesupportedpackages_valid_rem_handles_several_packages(restore_kbot_singleton) -> None:
    update_supported_packages("add probe_a,probe_b 5")

    update_supported_packages("rem probe_a,probe_b")

    assert compare("eq", [logger.isEnabledFor(FINEST, p) for p in ("probe_a", "probe_b")], [False, False])


@pytest.mark.parametrize(
    "command",
    ["add probe_pkg_only_name", "add probe_pkg notanumber", "unknown command", "add", "rem", ""],
)
def test_updatesupportedpackages_invalid_command_is_noop(restore_kbot_singleton: dict, command: str) -> None:
    update_supported_packages(command)

    assert compare("eq", dict(logger._KbotLogger__filters), restore_kbot_singleton)  # noqa: SLF001


def test_updatesupportedpackages_invalid_command_logs_warning(restore_kbot_singleton, fake_recording_handler) -> None:
    logger.addHandler(fake_recording_handler)

    update_supported_packages("unknown command")

    assert compare("in", "Invalid logger command", [r.getMessage() for r in fake_recording_handler.records])


def test_updatesupportedpackages_invalid_swallows_addpackage_errors(
    mocker, restore_kbot_singleton, fake_recording_handler
) -> None:
    logger.addHandler(fake_recording_handler)
    mocker.patch.object(logger, "add_package", autospec=True, side_effect=RuntimeError("boom"))

    update_supported_packages("add probe_pkg 3")

    assert compare(
        "in",
        "Failed to apply debug command (mode=add, package=probe_pkg)",
        [r.getMessage() for r in fake_recording_handler.records],
    )


def test_updatesupportedpackages_valid_camelcase_alias_delegates(restore_kbot_singleton) -> None:
    UpdateSupportedPackages("add probe_pkg 5")

    assert compare("eq", logger.isEnabledFor(FINEST, "probe_pkg"), True)
