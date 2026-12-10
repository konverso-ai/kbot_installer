"""Tests for auth.http.basic_auth module."""

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from auth.http.basic_auth import BasicAuth
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    "username, password, expected",
    [("u", "p", "dTpw"), ("git", "token", "Z2l0OnRva2Vu")],
)
def test_encodesecret_valid_base64_credentials(username: str, password: str, expected: str) -> None:
    auth = BasicAuth(username=username, password=SecretStr(password))
    assert compare("eq", auth.secret.get_secret_value(), expected)


@pytest.mark.parametrize("key, expected", [("username", "git"), ("password", "token")])
def test_remotekwargs_valid_exposes_plain_credentials(key: str, expected: str) -> None:
    auth = BasicAuth(username="git", password=SecretStr("token"))
    assert compare("eq", auth.remote_kwargs()[key], expected)


def test_headervalue_valid_uses_basic_prefix() -> None:
    auth = BasicAuth(username="u", password=SecretStr("p"))
    assert compare("eq", auth.header_value, "Basic dTpw")


def test_authflow_valid_sets_basic_authorization_header() -> None:
    auth = BasicAuth(username="u", password=SecretStr("p"))
    request = httpx.Request("GET", "https://example.com")
    authenticated = next(auth.auth_flow(request))
    assert compare("eq", authenticated.headers["Authorization"], "Basic dTpw")


@pytest.mark.parametrize(
    "params, expected",
    [
        ({"username": "", "password": SecretStr("p")}, ValidationError),
        ({"password": SecretStr("p")}, ValidationError),
        ({"username": "u"}, ValidationError),
        ({"username": "u", "password": SecretStr("")}, ValidationError),
    ],
    ids=["empty-username", "missing-username", "missing-password", "empty-password"],
)
def test_basicauth_invalid_rejects_bad_input(params: dict, expected: type[BaseException]) -> None:
    with pytest.raises(expected):
        _ = BasicAuth(**params)
