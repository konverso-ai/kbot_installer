"""Tests for credentials.bitbucket.ssh_bitbucket_credentials module."""

from pytest_mock import MockerFixture

from credentials.bitbucket.ssh_bitbucket_credentials import SshBitbucketCredentials
from utils.utils_for_unit_tests import compare


def test_missingenvvars_valid_delegates_to_ssh_utils(mocker: MockerFixture) -> None:
    """Test missing_env_vars returns the shared SSH helper result."""
    mocker.patch(
        "credentials.bitbucket.ssh_bitbucket_credentials.ssh_missing_env_vars", autospec=True, return_value=["x"]
    )

    assert compare("eq", SshBitbucketCredentials().missing_env_vars(), ["x"])


def test_authkwargs_valid_delegates_to_ssh_utils(mocker: MockerFixture) -> None:
    """Test auth_kwargs returns the shared SSH helper result."""
    mocker.patch(
        "credentials.bitbucket.ssh_bitbucket_credentials.ssh_auth_kwargs", autospec=True, return_value={"username": "git"}
    )

    assert compare("eq", SshBitbucketCredentials().auth_kwargs(), {"username": "git"})
