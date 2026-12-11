"""Tests for security.vault.alias_vault."""

import pytest

from security.vault.alias_vault import AliasVault
from utils.utils_for_unit_tests import compare


def _get_config(name: str) -> str | None:
    """Signature of the settings reader injected in the vault."""


def test_get_valid_returns_target_setting_value(mocker) -> None:
    vault = AliasVault(get_config=mocker.create_autospec(_get_config, return_value="super-secret"))

    assert compare("eq", vault.get("db_password_prod"), "super-secret")


def test_get_valid_reads_the_key_as_setting_name(mocker) -> None:
    get_config = mocker.create_autospec(_get_config, return_value="x")

    AliasVault(get_config=get_config).get("db_password_prod")

    get_config.assert_called_once_with("db_password_prod")


def test_get_valid_returns_empty_target_value(mocker) -> None:
    vault = AliasVault(get_config=mocker.create_autospec(_get_config, return_value=""))

    assert compare("eq", vault.get("empty_setting"), "")


def test_get_invalid_raises_runtime_error_when_target_undefined(mocker) -> None:
    vault = AliasVault(get_config=mocker.create_autospec(_get_config, return_value=None))

    with pytest.raises(RuntimeError, match="'missing_setting' is not defined"):
        vault.get("missing_setting")
