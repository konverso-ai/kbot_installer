"""Tests for writer.text_writer module."""

import pytest
from writer import text_writer
from writer.text_writer import TextWriter


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        pytest.param({}, {"encoding": "utf-8"}, id="default-utf8"),
        pytest.param({"encoding": "latin-1"}, {"encoding": "latin-1"}, id="custom-encoding"),
        pytest.param({"newline": ""}, {"encoding": "utf-8", "newline": ""}, id="extra-kwarg"),
    ],
)
def test_write_valid_forwards_kwargs_to_write_text(mock_path, kwargs, expected) -> None:
    """It forwards the content and merged kwargs to Path.write_text."""
    TextWriter().write("hello", "out.txt", **kwargs)

    mock_path.write_text.assert_called_once_with("hello", **expected)


def test_write_valid_resolves_path_with_ensure_file_path(mock_path) -> None:
    """It resolves the destination through ensure_file_path."""
    TextWriter().write("hello", "out.txt")

    text_writer.ensure_file_path.assert_called_once_with("out.txt")
