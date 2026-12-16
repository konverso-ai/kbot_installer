"""Tests for writer.base module."""

from utils.utils_for_unit_tests import compare
from writer.base import Writer


def test_writer_valid_protocol_write_returns_none() -> None:
    """It exposes a write method whose protocol body returns None."""
    assert compare("is", Writer.write(None, "content", "path"), None)
