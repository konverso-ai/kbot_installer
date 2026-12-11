"""Tests for auth.http.auth_mixin module."""

import httpx
import pytest
from pydantic import SecretStr

from auth.http.auth_mixin import AuthMixin
from auth.http.base import RequiredSecret
from utils.utils_for_unit_tests import compare


class _ExampleAuth(AuthMixin):
    secret: RequiredSecret


@pytest.mark.parametrize(
    "prefix, expected",
    [("Bearer", "Bearer token"), ("", "token")],
    ids=["with-prefix", "without-prefix"],
)
def test_headervalue_valid_formats_header(prefix: str, expected: str) -> None:
    auth = _ExampleAuth(secret=SecretStr("token"), prefix=prefix)
    assert compare("eq", auth.header_value, expected)


@pytest.mark.parametrize(
    "header_name, expected_header",
    [("Authorization", "Authorization"), ("X-Api-Key", "X-Api-Key")],
)
def test_authflow_valid_sets_request_header(header_name: str, expected_header: str) -> None:
    auth = _ExampleAuth(secret=SecretStr("k"), prefix="APIKey", header_name=header_name)
    request = httpx.Request("GET", "https://example.com")
    authenticated = next(auth.auth_flow(request))
    assert compare("eq", authenticated.headers[expected_header], "APIKey k")


def test_authflow_valid_yields_same_request() -> None:
    auth = _ExampleAuth(secret=SecretStr("k"), prefix="Bearer")
    request = httpx.Request("GET", "https://example.com")
    assert compare("is", next(auth.auth_flow(request)), request)


def test_remotekwargs_valid_returns_empty_dict() -> None:
    auth = _ExampleAuth(secret=SecretStr("token"), prefix="Bearer")
    assert compare("eq", auth.remote_kwargs(), {})
