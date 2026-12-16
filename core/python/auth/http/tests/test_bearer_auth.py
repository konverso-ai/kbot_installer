"""Tests for auth.http.bearer_auth module."""

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from auth.http.bearer_auth import BearerAuth
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    "attribute, expected",
    [("header_value", "Bearer my-token"), ("prefix", "Bearer"), ("header_name", "Authorization")],
)
def test_bearerauth_valid_defaults(attribute: str, expected: str) -> None:
    auth = BearerAuth(secret=SecretStr("my-token"))
    assert compare("eq", getattr(auth, attribute), expected)


def test_authflow_valid_sets_authorization_header() -> None:
    auth = BearerAuth(secret=SecretStr("my-token"))
    request = httpx.Request("GET", "https://example.com")
    authenticated = next(auth.auth_flow(request))
    assert compare("eq", authenticated.headers["Authorization"], "Bearer my-token")


@pytest.mark.parametrize(
    "params, expected",
    [({"secret": SecretStr("")}, ValidationError), ({}, ValidationError)],
    ids=["empty-secret", "missing-secret"],
)
def test_bearerauth_invalid_rejects_bad_secret(params: dict, expected: type[BaseException]) -> None:
    with pytest.raises(expected):
        _ = BearerAuth(**params)
