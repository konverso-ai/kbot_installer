"""Tests for credentials.hashicorp_credentials module."""

import pytest

from credentials.hashicorp_credentials import HashicorpCredentials
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        pytest.param({}, ["VAULT_ADDR", "VAULT_TOKEN"], id="none"),
        pytest.param({"VAULT_ADDR": "http://v"}, ["VAULT_TOKEN"], id="addr-only"),
        pytest.param({"VAULT_TOKEN": "t"}, ["VAULT_ADDR"], id="token-only"),
        pytest.param({"VAULT_ADDR": "http://v", "VAULT_TOKEN": "t"}, [], id="both"),
    ],
)
def test_missingenvvars_valid_lists_unset_variables(kwargs: dict[str, str], expected: list[str]) -> None:
    """Test missing_env_vars lists the unset variables."""
    assert compare("eq", HashicorpCredentials(**kwargs).missing_env_vars(), expected)


def test_url_valid_read_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test the url is read from VAULT_ADDR."""
    monkeypatch.setenv("VAULT_ADDR", "http://env")

    assert compare("eq", HashicorpCredentials().url, "http://env")
