"""Tests for auth.http.base module."""

import pytest
from pydantic import SecretStr

from auth.http.base import HttpAuthBase
from utils.utils_for_unit_tests import compare


class _ConcreteHttpAuth(HttpAuthBase):
    def auth_flow(self, request):
        yield request

    def remote_kwargs(self):
        return {}


@pytest.mark.parametrize(
    "attribute, expected",
    [("header_name", "Authorization"), ("prefix", "")],
)
def test_httpauthbase_valid_default_fields(attribute: str, expected: str) -> None:
    auth = _ConcreteHttpAuth()
    assert compare("eq", getattr(auth, attribute), expected)


def test_httpauthbase_valid_default_secret_is_empty() -> None:
    auth = _ConcreteHttpAuth()
    assert compare("eq", auth.secret.get_secret_value(), "")


@pytest.mark.parametrize(
    "attribute, expected",
    [("header_name", "X-Custom"), ("prefix", "Token")],
)
def test_httpauthbase_valid_custom_fields(attribute: str, expected: str) -> None:
    auth = _ConcreteHttpAuth(header_name="X-Custom", prefix="Token", secret=SecretStr("abc"))
    assert compare("eq", getattr(auth, attribute), expected)


def test_httpauthbase_valid_custom_secret() -> None:
    auth = _ConcreteHttpAuth(secret=SecretStr("abc"))
    assert compare("eq", auth.secret.get_secret_value(), "abc")


def test_gitclienvironment_valid_defaults_to_none() -> None:
    auth = _ConcreteHttpAuth()
    assert compare("is", auth.git_cli_environment({"A": "1"}), None)


def test_httpauthbase_invalid_cannot_instantiate_without_implementations() -> None:
    with pytest.raises(TypeError):
        _ = HttpAuthBase()
