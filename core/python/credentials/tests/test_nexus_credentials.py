"""Tests for credentials.nexus_credentials module."""

import pytest

from credentials.nexus_credentials import NexusCredentials
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        pytest.param({}, ["NEXUS_USERNAME", "NEXUS_PASSWORD"], id="none"),
        pytest.param({"NEXUS_USERNAME": "u"}, ["NEXUS_PASSWORD"], id="username-only"),
        pytest.param({"NEXUS_PASSWORD": "p"}, ["NEXUS_USERNAME"], id="password-only"),
        pytest.param({"NEXUS_USERNAME": "u", "NEXUS_PASSWORD": "p"}, [], id="both"),
    ],
)
def test_missingenvvars_valid_lists_unset_variables(kwargs: dict[str, str], expected: list[str]) -> None:
    """Test missing_env_vars lists the unset variables."""
    assert compare("eq", NexusCredentials(**kwargs).missing_env_vars(), expected)


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        pytest.param({}, {}, id="none"),
        pytest.param({"NEXUS_USERNAME": "u"}, {}, id="username-only"),
        pytest.param({"NEXUS_PASSWORD": "p"}, {}, id="password-only"),
        pytest.param(
            {"NEXUS_USERNAME": "u", "NEXUS_PASSWORD": "p"},
            {"username": "u", "password": "p"},
            id="both",
        ),
    ],
)
def test_authkwargs_valid_requires_both_fields(kwargs: dict[str, str], expected: dict[str, object]) -> None:
    """Test auth_kwargs is empty unless username and password are set."""
    assert compare("eq", NexusCredentials(**kwargs).auth_kwargs(), expected)


@pytest.mark.parametrize("variable", ["NEXUS_USERNAME", "NEXUS_USER"])
def test_username_valid_read_from_env_aliases(monkeypatch: pytest.MonkeyPatch, variable: str) -> None:
    """Test the username is read from either environment alias."""
    monkeypatch.setenv(variable, "env-user")

    assert compare("eq", NexusCredentials().username, "env-user")
