"""Tests for the github_provider module."""

import pytest

from auth.ssh.ssh_auth import SshAuth
from git.provider.github_provider import GithubProvider
from git.provider.provider_mixin import ProviderMixin
from utils.utils_for_unit_tests import compare


def test_githubprovider_valid_inherits_from_provider_mixin() -> None:
    """GithubProvider derives from ProviderMixin."""
    assert compare("eq", issubclass(GithubProvider, ProviderMixin), True)


@pytest.mark.parametrize(
    ("attribute", "expected"),
    [
        ("name", "github"),
        ("ssh_host", "github.com"),
        ("base_url", "https://{name}.com/{account_name}/{repository_name}.git"),
        ("branch_url", "https://github.com/{account_name}/{repository_name}/tree/{branch_name}"),
        ("default_branches", ["main", "dev"]),
    ],
)
def test_githubprovider_valid_class_attributes(attribute: str, expected: object) -> None:
    """GithubProvider only sets its Github-specific attributes."""
    assert compare("eq", getattr(GithubProvider, attribute), expected)


def test_githubprovider_valid_init_default_branches(mock_versioner) -> None:
    """The instance falls back to the Github default branches."""
    assert compare("eq", GithubProvider("acme", versioner=mock_versioner).branches, ["main", "dev"])


def test_githubprovider_valid_clone_uses_https_url(mock_versioner) -> None:
    """Without SSH auth the HTTPS Github URL is cloned."""
    GithubProvider("acme", versioner=mock_versioner).clone_and_checkout("repo", "/test/path", branch="main")
    mock_versioner.clone.assert_called_once_with("https://github.com/acme/repo.git", "/test/path")


def test_githubprovider_valid_clone_uses_ssh_url(mocker, mock_versioner) -> None:
    """With SSH auth the git@ Github URL is cloned."""
    mock_versioner._get_auth.return_value = mocker.create_autospec(SshAuth, spec_set=True, instance=True)
    GithubProvider("acme", versioner=mock_versioner).clone_and_checkout("repo", "/test/path")
    mock_versioner.clone.assert_called_once_with("git@github.com:acme/repo.git", "/test/path")


def test_githubprovider_valid_branch_url() -> None:
    """The branch web URL is built from the template."""
    provider = GithubProvider("acme", versioner=None)
    assert compare("eq", provider.get_branch_url("repo", "dev"), "https://github.com/acme/repo/tree/dev")


def test_githubprovider_valid_remote_exists_uses_https_url(mock_versioner) -> None:
    """remote_exists asks the versioner about the HTTPS URL."""
    GithubProvider("acme", versioner=mock_versioner).remote_exists("repo")
    mock_versioner.remote_exists.assert_called_once_with("https://github.com/acme/repo.git")
