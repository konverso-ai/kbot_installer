"""Tests for installer_support.logging_config."""

import logging
from pathlib import Path
from typing import Any
from unittest.mock import NonCallableMagicMock

import pytest
from pytest_mock import MockerFixture

from installer_support import logging_config
from installer_support.logging_config import DetailedFormatter, setup_logging
from utils.utils_for_unit_tests import compare


def _record(**overrides: Any) -> logging.LogRecord:
    values = {
        "name": "pkg",
        "level": logging.INFO,
        "pathname": "/p/mod.py",
        "lineno": 12,
        "msg": "hello %s",
        "args": ("world",),
        "exc_info": None,
        "func": "run",
    }
    values.update(overrides)
    return logging.LogRecord(**values)


def _frame(**attrs: Any) -> NonCallableMagicMock:
    frame_info = NonCallableMagicMock(spec_set=["filename", "frame"])
    frame_info.filename = attrs["filename"]
    frame_info.frame = attrs.get("frame")
    return frame_info


@pytest.mark.parametrize(
    "class_name, expected",
    [
        pytest.param("", "INFO pkg.run(12): hello world", id="without-class"),
        pytest.param("Service", "INFO pkg.Service.run(12): hello world", id="with-class"),
    ],
)
def test_detailedformatter_valid_formats_level_logger_class_function_line_message(
    mocker: MockerFixture, class_name: str, expected: str
) -> None:
    mocker.patch.object(DetailedFormatter, "_extract_class_name", autospec=True, return_value=class_name)

    assert compare("eq", DetailedFormatter().format(_record()), expected)


def test_detailedformatter_valid_appends_the_exception_traceback(mocker: MockerFixture) -> None:
    mocker.patch.object(DetailedFormatter, "_extract_class_name", autospec=True, return_value="")
    record = _record(exc_info=(ValueError, ValueError("boom"), None))

    assert compare("in", "\nValueError: boom", DetailedFormatter().format(record))


@pytest.mark.parametrize(
    "f_locals, expected",
    [
        pytest.param({"self": logging.Formatter()}, "Formatter", id="method-frame"),
        pytest.param({"x": 1}, "", id="function-frame"),
    ],
)
def test_extractclassname_valid_reads_self_of_the_logging_frame(
    mocker: MockerFixture, f_locals: dict[str, Any], expected: str
) -> None:
    frame = NonCallableMagicMock(spec_set=["f_locals"])
    frame.f_locals = f_locals
    mocker.patch.object(DetailedFormatter, "_find_logging_frame", autospec=True, return_value=frame)

    assert compare("eq", DetailedFormatter()._extract_class_name(_record()), expected)


def test_extractclassname_valid_returns_empty_without_frame(mocker: MockerFixture) -> None:
    mocker.patch.object(DetailedFormatter, "_find_logging_frame", autospec=True, return_value=None)

    assert compare("eq", DetailedFormatter()._extract_class_name(_record()), "")


def test_extractclassname_valid_returns_empty_when_the_lookup_fails(mocker: MockerFixture) -> None:
    mocker.patch.object(DetailedFormatter, "_find_logging_frame", autospec=True, side_effect=RuntimeError("boom"))

    assert compare("eq", DetailedFormatter()._extract_class_name(_record()), "")


def test_findloggingframe_valid_returns_the_frame_of_the_record_file(mocker: MockerFixture) -> None:
    wanted = NonCallableMagicMock(spec_set=[])
    stack = [
        _frame(filename="/x/logging_config.py"),
        _frame(filename="/lib/logging/__init__.py"),
        _frame(filename="/other.py"),
        _frame(filename="/p/mod.py", frame=wanted),
    ]
    mocker.patch("installer_support.logging_config.inspect.stack", autospec=True, return_value=stack)

    assert compare("is", DetailedFormatter()._find_logging_frame(_record()), wanted)


def test_findloggingframe_valid_returns_none_when_no_frame_matches(mocker: MockerFixture) -> None:
    stack = [_frame(filename="/x/logging_config.py"), _frame(filename="/other.py")]
    mocker.patch("installer_support.logging_config.inspect.stack", autospec=True, return_value=stack)

    assert compare("is", DetailedFormatter()._find_logging_frame(_record()), None)


@pytest.mark.parametrize(
    "filename, expected",
    [
        ("/src/installer_support/logging_config.py", True),
        ("/lib/python/logging/__init__.py", True),
        ("/src/other.py", False),
    ],
)
def test_shouldskipframe_valid_skips_logging_internals(filename: str, expected: bool) -> None:
    assert compare("eq", DetailedFormatter()._should_skip_frame(filename), expected)


@pytest.mark.parametrize("config_name", ["logging.conf", "missing.conf"], ids=["config-file", "fallback"])
def test_setuplogging_valid_caps_the_azure_logger_at_warning(
    tmp_path: Path, isolated_logging: Any, config_name: str
) -> None:
    (tmp_path / "logging.conf").write_text("", encoding="utf-8")
    logging.getLogger("azure").setLevel(logging.NOTSET)

    setup_logging(tmp_path / config_name)

    assert compare("eq", logging.getLogger("azure").level, logging.WARNING)


def test_setuplogging_valid_falls_back_to_basic_config_at_info_level(tmp_path: Path, isolated_logging: Any) -> None:
    setup_logging(tmp_path / "missing.conf")

    assert compare("eq", isolated_logging.basic_config.call_args.kwargs["level"], logging.INFO)


def test_setuplogging_valid_fallback_handler_uses_the_detailed_formatter(
    tmp_path: Path, isolated_logging: Any
) -> None:
    setup_logging(tmp_path / "missing.conf")

    handler = isolated_logging.basic_config.call_args.kwargs["handlers"][0]
    assert compare("eq", type(handler.formatter), DetailedFormatter)


def test_setuplogging_valid_loads_the_config_file_next_to_a_kbot_installer_log(
    tmp_path: Path, isolated_logging: Any
) -> None:
    config = tmp_path / "logging.conf"
    config.write_text("", encoding="utf-8")

    setup_logging(config)

    isolated_logging.file_config.assert_called_once_with(
        str(config),
        defaults={"log_file": str(config.resolve().parent / "kbot_installer.log")},
        disable_existing_loggers=False,
    )


def test_setuplogging_valid_defaults_to_the_repository_logging_conf(isolated_logging: Any) -> None:
    setup_logging()

    expected = Path(logging_config.__file__).resolve().parents[3] / "logging.conf"
    assert compare("eq", isolated_logging.file_config.call_args.args[0], str(expected))


def test_setuplogging_valid_installs_the_detailed_formatter_on_every_handler(
    tmp_path: Path, mocker: MockerFixture, isolated_logging: Any
) -> None:
    config = tmp_path / "logging.conf"
    config.write_text("", encoding="utf-8")
    handler = logging.NullHandler()
    mocker.patch.object(logging.root, "handlers", [handler])

    setup_logging(config)

    assert compare("eq", type(handler.formatter), DetailedFormatter)
