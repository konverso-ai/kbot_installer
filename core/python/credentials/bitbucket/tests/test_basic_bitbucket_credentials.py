"""Tests for credentials.bitbucket.basic_bitbucket_credentials module."""

import pytest

from credentials.bitbucket.basic_bitbucket_credentials import BasicBitbucketCredentials
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        pytest.param({}, ["BITBUCKET_USERNAME", "BITBUCKET_APP_PASSWORD"], id="none"),
        pytest.param({"username": "u"}, ["BITBUCKET_APP_PASSWORD"], id="username-only"),
        pytest.param({"BITBUCKET_APP_PASSWORD": "p"}, ["BITBUCKET_USERNAME"], id="password-only"),
        pytest.param({"username": "u", "BITBUCKET_APP_PASSWORD": "p"}, [], id="both"),
    ],
)
def test_missingenvvars_valid_lists_unset_variables(kwargs: dict[str, str], expected: list[str]) -> None:
    """Test missing_env_vars lists the unset variables."""
    assert compare("eq", BasicBitbucketCredentials(**kwargs).missing_env_vars(), expected)


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        pytest.param({}, {}, id="none"),
        pytest.param({"username": "u"}, {}, id="username-only"),
        pytest.param({"BITBUCKET_APP_PASSWORD": "p"}, {}, id="password-only"),
        pytest.param(
            {"username": "u", "BITBUCKET_APP_PASSWORD": "p"},
            {"username": "u", "password": "p"},
            id="both",
        ),
    ],
)
def test_authkwargs_valid_requires_both_fields(kwargs: dict[str, str], expected: dict[str, object]) -> None:
    """Test auth_kwargs is empty unless username and password are set."""
    assert compare("eq", BasicBitbucketCredentials(**kwargs).auth_kwargs(), expected)


def test_username_valid_read_from_prefixed_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test the username is read from BITBUCKET_USERNAME."""
    monkeypatch.setenv("BITBUCKET_USERNAME", "env-user")

    assert compare("eq", BasicBitbucketCredentials().username, "env-user")
