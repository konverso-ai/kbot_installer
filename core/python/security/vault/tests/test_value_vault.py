"""Tests for security.vault.value_vault."""

from security.vault.value_vault import ValueVault
from utils.utils_for_unit_tests import compare


def test_get_valid_returns_key() -> None:
    assert compare("eq", ValueVault().get("https://bot.example.com/api"), "https://bot.example.com/api")
