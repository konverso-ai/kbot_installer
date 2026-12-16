"""Tests for service.errors module."""

import pytest
from service.errors import NexusHttpError
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        pytest.param((404, "Not found"), "HttpError(404, Not found)", id="with-message"),
        pytest.param((500,), "HttpError(500, )", id="default-message"),
    ],
)
def test_nexushttperror_valid_str_formats_status_and_message(args, expected) -> None:
    """It formats the status code and message in its string form."""
    assert compare("eq", str(NexusHttpError(*args)), expected)


def test_nexushttperror_valid_keeps_status_code() -> None:
    """It exposes the status code."""
    assert compare("eq", NexusHttpError(404, "x").status_code, 404)


def test_nexushttperror_valid_keeps_message() -> None:
    """It exposes the message."""
    assert compare("eq", NexusHttpError(404, "x").message, "x")
