"""Tests for versioner.author module."""

import pytest
from pydantic import ValidationError

from git.versioner.author import Author
from utils.utils_for_unit_tests import compare

_AUTHOR = {"name": "Jane Doe", "email": "jane@example.org"}


@pytest.mark.parametrize(
    "params, expected",
    [
        ({"name": "Git Versioner", "email": "versioner@example.com"}, "Git Versioner <versioner@example.com>"),
        (_AUTHOR, "Jane Doe <jane@example.org>"),
    ],
)
def test_formatted_valid_returns_git_author_string(params: dict, expected: str) -> None:
    assert compare("eq", Author(**params).formatted, expected)


def test_tostr_valid_returns_formatted_author() -> None:
    assert compare("eq", Author(**_AUTHOR).to_str(), "Jane Doe <jane@example.org>")


def test_tobytes_valid_returns_encoded_author() -> None:
    assert compare("eq", Author(**_AUTHOR).to_bytes(), b"Jane Doe <jane@example.org>")


@pytest.mark.parametrize(
    "params, expected",
    [
        pytest.param({"name": "", "email": "a@b.c"}, ValidationError, id="empty-name"),
        pytest.param({"name": "A", "email": ""}, ValidationError, id="empty-email"),
    ],
)
def test_author_invalid_empty_field_raises(params: dict, expected: type[Exception]) -> None:
    with pytest.raises(expected):
        Author(**params)
