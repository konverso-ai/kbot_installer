"""Tests for the url module."""

import pytest

from auth.ssh.ssh_auth import SshAuth
from git.provider.url import build_git_url
from utils.utils_for_unit_tests import compare

_HTTPS_TEMPLATE = "https://{name}.example.com/{account_name}/{repository_name}.git"


def test_build_git_url_valid_https_without_auth() -> None:
    """It builds an HTTPS URL when auth is None."""
    url = build_git_url(
        name="github",
        account_name="acme",
        repository_name="repo",
        base_url=_HTTPS_TEMPLATE,
        ssh_host="github.example.com",
        auth=None,
    )
    assert compare("eq", url, "https://github.example.com/acme/repo.git")


def test_build_git_url_valid_https_with_non_ssh_auth() -> None:
    """It builds an HTTPS URL when auth is not an SshAuth instance."""
    url = build_git_url(
        name="bitbucket",
        account_name="acme",
        repository_name="repo",
        base_url=_HTTPS_TEMPLATE,
        ssh_host="bitbucket.example.com",
        auth=object(),
    )
    assert compare("eq", url, "https://bitbucket.example.com/acme/repo.git")


@pytest.mark.parametrize("base_url", [_HTTPS_TEMPLATE, ""], ids=["with_base_url", "without_base_url"])
def test_build_git_url_valid_ssh_with_ssh_auth(mocker, base_url: str) -> None:
    """It builds an SSH URL for SshAuth and does not need base_url."""
    url = build_git_url(
        name="github",
        account_name="acme",
        repository_name="repo",
        base_url=base_url,
        ssh_host="github.example.com",
        auth=mocker.create_autospec(SshAuth, spec_set=True, instance=True),
    )
    assert compare("eq", url, "git@github.example.com:acme/repo.git")


def test_build_git_url_valid_substitutes_every_placeholder() -> None:
    """It substitutes name, account_name and repository_name in base_url."""
    url = build_git_url(
        name="myprovider",
        account_name="myaccount",
        repository_name="myrepo",
        base_url="https://{name}.example.com/{account_name}/{repository_name}",
        ssh_host="ignored.example.com",
        auth=None,
    )
    assert compare("eq", url, "https://myprovider.example.com/myaccount/myrepo")


@pytest.mark.parametrize(
    ("base_url", "use_ssh", "message"),
    [
        pytest.param(_HTTPS_TEMPLATE, False, "account_name is required", id="no_account_https"),
        pytest.param("", True, "account_name is required", id="no_account_ssh"),
    ],
)
def test_build_git_url_invalid_missing_account_name(mocker, base_url: str, use_ssh: bool, message: str) -> None:  # noqa: FBT001
    """It raises ValueError when account_name is empty, regardless of auth."""
    auth = mocker.create_autospec(SshAuth, spec_set=True, instance=True) if use_ssh else None
    with pytest.raises(ValueError, match=message):
        build_git_url(
            name="github",
            account_name="",
            repository_name="repo",
            base_url=base_url,
            ssh_host="github.example.com",
            auth=auth,
        )


def test_build_git_url_invalid_missing_base_url_for_https() -> None:
    """It raises ValueError when base_url is empty and auth is not SSH."""
    with pytest.raises(ValueError, match="base_url is required"):
        build_git_url(
            name="github",
            account_name="acme",
            repository_name="repo",
            base_url="",
            ssh_host="github.example.com",
            auth=None,
        )
