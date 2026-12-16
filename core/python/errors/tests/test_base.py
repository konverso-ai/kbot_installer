"""Tests for errors.base."""

import pytest

from errors.base import ErrorCode
from utils.utils_for_unit_tests import compare


class _Sample(ErrorCode):
    code = "KB1"
    message = "default message"
    level = "info"


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        pytest.param({}, "KB1: default message", id="defaults"),
        pytest.param({"message": "custom"}, "KB1: custom", id="message-override"),
        pytest.param({"message": ""}, "KB1: default message", id="empty-message-ignored"),
    ],
)
def test_errorcode_valid_str_formats_code_and_message(params: dict, expected: str) -> None:
    assert compare("eq", str(_Sample(**params)), expected)


def test_errorcode_valid_repr_equals_str() -> None:
    assert compare("eq", repr(_Sample(message="x")), "KB1: x")


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        pytest.param({}, "info", id="class-default"),
        pytest.param({"level": "error"}, "error", id="override"),
    ],
)
def test_errorcode_valid_level_resolution(params: dict, expected: str) -> None:
    assert compare("eq", _Sample(**params).level, expected)


def test_errorcode_valid_override_does_not_leak_to_class() -> None:
    _Sample(message="custom", level="error")

    assert compare("eq", (_Sample.message, _Sample.level), ("default message", "info"))


def _raise_and_swallow() -> None:
    try:
        raise _Sample
    except Exception:  # noqa: BLE001
        return


def test_errorcode_invalid_not_caught_by_except_exception() -> None:
    with pytest.raises(_Sample):
        _raise_and_swallow()
