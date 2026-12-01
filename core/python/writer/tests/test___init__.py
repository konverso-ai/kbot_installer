"""Tests for the writer package exports."""

import writer
from utils.utils_for_unit_tests import compare
from writer.text_writer import TextWriter


def test_init_valid_exports_text_writer() -> None:
    """It exports TextWriter."""
    assert compare("is", writer.TextWriter, TextWriter)
