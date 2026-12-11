"""Tests for the bitbucket_provider module."""

import pytest

from auth.ssh.ssh_auth import SshAuth
from git.provider.bitbucket_provider import BitbucketProvider
from git.provider.provider_mixin import ProviderMixin
from utils.utils_for_unit_tests import compare


def test_bitbucketprovider_valid_inherits_from_provider_mixin() -> None:
    """BitbucketProvider derives from ProviderMixin."""
    assert compare("eq", issubclass(BitbucketProvider, ProviderMixin), True)


@pytest.mark.parametrize(
    ("attribute", "expected"),
    [
        ("name", "bitbucket"),
        ("ssh_host", "ssh.bitbucket.org"),
        ("base_url", "https://{name}.org/{account_name}/{repository_name}.git"),
        ("branch_url", "https://bitbucket.org/{account_name}/{repository_name}/branch/{branch_name}"),
        ("default_branches", ["master", "dev"]),
    ],
)
def test_bitbucketprovider_valid_class_attributes(attribute: str, expected: object) -> None:
    """BitbucketProvider only sets its Bitbucket-specific attributes."""
    assert compare("eq", getattr(BitbucketProvider, attribute), expected)


def test_bitbucketprovider_valid_init_default_branches(mock_versioner) -> None:
    """The instance falls back to the Bitbucket default branches."""
    assert compare("eq", BitbucketProvider("acme", versioner=mock_versioner).branches, ["master", "dev"])


def test_bitbucketprovider_valid_clone_uses_https_url(mock_versioner) -> None:
    """Without SSH auth the HTTPS Bitbucket URL is cloned."""
    BitbucketProvider("acme", versioner=mock_versioner).clone_and_checkout("repo", "/test/path", branch="main")
    mock_versioner.clone.assert_called_once_with("https://bitbucket.org/acme/repo.git", "/test/path")


def test_bitbucketprovider_valid_clone_uses_ssh_url(mocker, mock_versioner) -> None:
    """With SSH auth the git@ Bitbucket URL is cloned."""
    mock_versioner._get_auth.return_value = mocker.create_autospec(SshAuth, spec_set=True, instance=True)
    BitbucketProvider("acme", versioner=mock_versioner).clone_and_checkout("repo", "/test/path")
    mock_versioner.clone.assert_called_once_with("git@ssh.bitbucket.org:acme/repo.git", "/test/path")


def test_bitbucketprovider_valid_branch_url() -> None:
    """The branch web URL is built from the template."""
    provider = BitbucketProvider("acme", versioner=None)
    assert compare("eq", provider.get_branch_url("repo", "dev"), "https://bitbucket.org/acme/repo/branch/dev")


def test_bitbucketprovider_valid_remote_exists_uses_https_url(mock_versioner) -> None:
    """remote_exists asks the versioner about the HTTPS URL."""
    BitbucketProvider("acme", versioner=mock_versioner).remote_exists("repo")
    mock_versioner.remote_exists.assert_called_once_with("https://bitbucket.org/acme/repo.git")
