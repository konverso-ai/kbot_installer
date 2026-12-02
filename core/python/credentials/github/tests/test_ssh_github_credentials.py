"""Tests for credentials.github.ssh_github_credentials module."""

from pytest_mock import MockerFixture

from credentials.github.ssh_github_credentials import SshGithubCredentials
from utils.utils_for_unit_tests import compare


def test_missingenvvars_valid_delegates_to_ssh_utils(mocker: MockerFixture) -> None:
    """Test missing_env_vars returns the shared SSH helper result."""
    mocker.patch(
        "credentials.github.ssh_github_credentials.ssh_missing_env_vars", autospec=True, return_value=["x"]
    )

    assert compare("eq", SshGithubCredentials().missing_env_vars(), ["x"])


def test_authkwargs_valid_delegates_to_ssh_utils(mocker: MockerFixture) -> None:
    """Test auth_kwargs returns the shared SSH helper result."""
    mocker.patch(
        "credentials.github.ssh_github_credentials.ssh_auth_kwargs", autospec=True, return_value={"username": "git"}
    )

    assert compare("eq", SshGithubCredentials().auth_kwargs(), {"username": "git"})
