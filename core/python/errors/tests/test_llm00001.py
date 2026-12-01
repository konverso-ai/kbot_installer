"""Tests for errors.llm00001."""

import pytest

from errors.llm00001 import LLM00001
from utils.utils_for_unit_tests import compare


def test_llm00001_valid_str_contains_code_and_message() -> None:
    assert compare("eq", str(LLM00001()), "LLM00001: Prompt blocked by a guardrail")


def test_llm00001_valid_level_default() -> None:
    assert compare("eq", LLM00001().level, "debug")


def test_llm00001_invalid_raised_as_base_exception() -> None:
    with pytest.raises(LLM00001):
        raise LLM00001
