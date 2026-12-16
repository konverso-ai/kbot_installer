"""Tests for git.auth_protocol module."""

from types import SimpleNamespace

import pytest

from git.auth_protocol import GitAuthProtocol
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    ("attributes", "expected"),
    [
        pytest.param(["auth_flow", "remote_kwargs", "git_cli_environment"], True, id="complete"),
        pytest.param(["auth_flow", "remote_kwargs"], False, id="missing-environment"),
        pytest.param(["remote_kwargs", "git_cli_environment"], False, id="missing-auth-flow"),
    ],
)
def test_gitauthprotocol_valid_structural_check(attributes: list[str], expected: bool) -> None:
    candidate = SimpleNamespace(**dict.fromkeys(attributes, print))

    assert compare("eq", isinstance(candidate, GitAuthProtocol), expected)
