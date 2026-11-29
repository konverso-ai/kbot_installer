"""Tests for security.vault.environment_vault."""

import pytest

from security.vault.environment_vault import EnvironmentVault
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    ("name", "value"),
    [
        pytest.param("KBOT_TEST_SECRET", "super-secret", id="plain"),
        pytest.param("A::B", "value", id="separator-kept-as-is"),
    ],
)
def test_get_valid_returns_environment_variable(monkeypatch: pytest.MonkeyPatch, name: str, value: str) -> None:
    monkeypatch.setenv(name, value)

    assert compare("eq", EnvironmentVault().get(name), value)


def test_get_invalid_raises_runtime_error_when_undefined(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("KBOT_TEST_SECRET", raising=False)

    with pytest.raises(RuntimeError, match="'KBOT_TEST_SECRET' is not defined"):
        EnvironmentVault().get("KBOT_TEST_SECRET")
