"""Tests for auth.http.apikey_auth module."""

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from auth.http.apikey_auth import ApikeyAuth
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    "attribute, expected",
    [("header_name", "X-Api-Key"), ("prefix", "APIKey"), ("header_value", "APIKey my-key")],
)
def test_apikeyauth_valid_defaults(attribute: str, expected: str) -> None:
    auth = ApikeyAuth(secret=SecretStr("my-key"))
    assert compare("eq", getattr(auth, attribute), expected)


def test_authflow_valid_sets_x_api_key_header() -> None:
    auth = ApikeyAuth(secret=SecretStr("secret-key"))
    request = httpx.Request("GET", "https://example.com")
    authenticated = next(auth.auth_flow(request))
    assert compare("eq", authenticated.headers["X-Api-Key"], "APIKey secret-key")


@pytest.mark.parametrize(
    "params, expected",
    [({"secret": SecretStr("")}, ValidationError), ({}, ValidationError)],
    ids=["empty-secret", "missing-secret"],
)
def test_apikeyauth_invalid_rejects_bad_secret(params: dict, expected: type[BaseException]) -> None:
    with pytest.raises(expected):
        _ = ApikeyAuth(**params)
