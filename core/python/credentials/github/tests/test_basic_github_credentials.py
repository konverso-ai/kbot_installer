"""Tests for credentials.github.basic_github_credentials module."""

import pytest

from credentials.github.basic_github_credentials import BasicGithubCredentials
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        pytest.param({}, ["GITHUB_TOKEN"], id="no-token"),
        pytest.param({"username": "u"}, ["GITHUB_TOKEN"], id="username-only"),
        pytest.param({"token": "t"}, [], id="token"),
    ],
)
def test_missingenvvars_valid_requires_token(kwargs: dict[str, str], expected: list[str]) -> None:
    """Test only the token is required."""
    assert compare("eq", BasicGithubCredentials(**kwargs).missing_env_vars(), expected)


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        pytest.param({}, {}, id="no-token"),
        pytest.param({"token": "t"}, {"username": "x-access-token", "password": "t"}, id="default-username"),
        pytest.param({"username": "u", "token": "t"}, {"username": "u", "password": "t"}, id="username"),
    ],
)
def test_authkwargs_valid_unwraps_token(kwargs: dict[str, str], expected: dict[str, object]) -> None:
    """Test auth_kwargs exposes the plain token and a default username."""
    assert compare("eq", BasicGithubCredentials(**kwargs).auth_kwargs(), expected)


def test_token_valid_read_from_prefixed_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test the token is read from GITHUB_TOKEN."""
    monkeypatch.setenv("GITHUB_TOKEN", "env-token")

    assert compare("eq", BasicGithubCredentials().auth_kwargs()["password"], "env-token")
