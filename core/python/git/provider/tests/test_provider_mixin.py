"""Tests for the provider_mixin module."""

from typing import ClassVar

import pytest

from auth.ssh.ssh_auth import SshAuth
from git.provider.base import ProviderBase
from git.provider.errors import ProviderError
from git.provider.provider_mixin import ProviderMixin
from git.versioner import VersionerError
from utils.utils_for_unit_tests import compare


class ConcreteProvider(ProviderMixin):
    """Concrete provider used to exercise ProviderMixin."""

    name = "concrete"
    ssh_host = "concrete.example.com"
    base_url = "https://{name}.example.com/{account_name}/{repository_name}.git"
    branch_url = "https://concrete.example.com/{account_name}/{repository_name}/tree/{branch_name}"
    default_branches: ClassVar[list[str]] = ["main", "dev"]


_URL = "https://concrete.example.com/acme/repo.git"


def test_providermixin_valid_is_provider_base() -> None:
    """ProviderMixin implements ProviderBase."""
    assert compare("eq", issubclass(ProviderMixin, ProviderBase), True)


@pytest.mark.parametrize(
    ("branches", "expected"),
    [(None, ["main", "dev"]), (["release", "stable"], ["release", "stable"])],
    ids=["class_default", "overridden"],
)
def test_providermixin_valid_init_branches(mock_versioner, branches: list[str] | None, expected: list[str]) -> None:
    """branches defaults to the class fallback list and can be overridden."""
    assert compare("eq", ConcreteProvider("acme", mock_versioner, branches=branches).branches, expected)


def test_providermixin_valid_init_copies_branches(mock_versioner) -> None:
    """Mutating an instance's branches leaves the class default intact."""
    ConcreteProvider("acme", mock_versioner, branches=["release"]).branches.append("extra")
    assert compare("eq", ConcreteProvider.default_branches, ["main", "dev"])


def test_clone_and_checkout_valid_clones_https_url(mock_versioner) -> None:
    """The HTTPS URL is cloned into the target path."""
    ConcreteProvider("acme", mock_versioner).clone_and_checkout("repo", "/target")
    mock_versioner.clone.assert_called_once_with(_URL, "/target")


def test_clone_and_checkout_valid_clones_ssh_url(mocker, mock_versioner) -> None:
    """With SSH auth the git@ URL is cloned."""
    mock_versioner._get_auth.return_value = mocker.create_autospec(SshAuth, spec_set=True, instance=True)
    ConcreteProvider("acme", mock_versioner).clone_and_checkout("repo", "/target")
    mock_versioner.clone.assert_called_once_with("git@concrete.example.com:acme/repo.git", "/target")


def test_clone_and_checkout_valid_checks_out_branch(mock_versioner) -> None:
    """The requested branch is checked out after cloning."""
    ConcreteProvider("acme", mock_versioner).clone_and_checkout("repo", "/target", branch="main", commit_id="abc")
    mock_versioner.checkout.assert_called_once_with("/target", "main")


def test_clone_and_checkout_valid_no_branch_no_checkout(mock_versioner) -> None:
    """Without a branch nothing is checked out."""
    ConcreteProvider("acme", mock_versioner).clone_and_checkout("repo", "/target")
    mock_versioner.checkout.assert_not_called()


def test_clone_and_checkout_valid_clones_once_per_target(mock_versioner) -> None:
    """A repeated call for the same repository and path does not clone again."""
    provider = ConcreteProvider("acme", mock_versioner)
    provider.clone_and_checkout("repo", "/target", branch="master")
    provider.clone_and_checkout("repo", "/target", branch="dev")
    mock_versioner.clone.assert_called_once_with(_URL, "/target")


def test_clone_and_checkout_valid_checks_out_each_branch(mock_versioner) -> None:
    """Each call checks out its own branch locally."""
    provider = ConcreteProvider("acme", mock_versioner)
    provider.clone_and_checkout("repo", "/target", branch="master")
    provider.clone_and_checkout("repo", "/target", branch="dev")
    compare_calls = [call.args for call in mock_versioner.checkout.call_args_list]
    assert compare("eq", compare_calls, [("/target", "master"), ("/target", "dev")])


def test_clone_and_checkout_valid_reclones_for_other_target(mock_versioner) -> None:
    """A different target path triggers a new clone."""
    provider = ConcreteProvider("acme", mock_versioner)
    provider.clone_and_checkout("repo", "/target-1")
    provider.clone_and_checkout("repo", "/target-2")
    compare_calls = [call.args for call in mock_versioner.clone.call_args_list]
    assert compare("eq", compare_calls, [(_URL, "/target-1"), (_URL, "/target-2")])


def test_clone_and_checkout_invalid_clone_failure(mock_versioner) -> None:
    """A clone failure is wrapped in ProviderError."""
    mock_versioner.clone.side_effect = VersionerError("Test error")
    with pytest.raises(ProviderError, match="Failed to clone repository"):
        ConcreteProvider("acme", mock_versioner).clone_and_checkout("repo", "/target")


def test_clone_and_checkout_invalid_checkout_failure_keeps_detail(mock_versioner) -> None:
    """A checkout failure is wrapped and keeps the versioner detail."""
    mock_versioner.checkout.side_effect = VersionerError("Version 'x' not found")
    with pytest.raises(ProviderError, match="Failed to checkout branch 'x'.*Version 'x' not found"):
        ConcreteProvider("acme", mock_versioner).clone_and_checkout("repo", "/target", branch="x")


@pytest.mark.parametrize(
    ("branch", "expected"), [("develop", "develop"), (None, "")], ids=["after_branch_clone", "after_plain_clone"]
)
def test_get_branch_valid_after_clone(mock_versioner, branch: str | None, expected: str) -> None:
    """get_branch returns the branch last used, or ''."""
    provider = ConcreteProvider("acme", mock_versioner)
    provider.clone_and_checkout("repo", "/target", branch=branch)
    assert compare("eq", provider.get_branch(), expected)


def test_get_branch_valid_empty_before_any_operation(mock_versioner) -> None:
    """get_branch is empty before any clone."""
    assert compare("eq", ConcreteProvider("acme", mock_versioner).get_branch(), "")


def test_get_name_valid_returns_name(mock_versioner) -> None:
    """get_name returns the configured provider name."""
    assert compare("eq", ConcreteProvider("acme", mock_versioner).get_name(), "concrete")


def test_get_branch_url_valid_formats_template(mock_versioner) -> None:
    """The branch web URL is built from the template."""
    url = ConcreteProvider("acme", mock_versioner).get_branch_url("repo", "dev")
    assert compare("eq", url, "https://concrete.example.com/acme/repo/tree/dev")


def test_get_branch_url_invalid_without_template(mock_versioner) -> None:
    """A provider without branch_url cannot build one."""
    provider = ConcreteProvider("acme", mock_versioner)
    provider.branch_url = ""
    with pytest.raises(ValueError, match="branch_url is required"):
        provider.get_branch_url("repo", "dev")


@pytest.mark.parametrize(
    ("outcome", "expected"),
    [(True, True), (False, False), (RuntimeError("network error"), False)],
    ids=["exists", "missing", "error"],
)
def test_remote_exists_valid_reports_versioner_answer(mock_versioner, outcome: object, expected: bool) -> None:  # noqa: FBT001
    """remote_exists mirrors the versioner and turns errors into False."""
    mock_versioner.remote_exists.side_effect = [outcome] if isinstance(outcome, Exception) else None
    mock_versioner.remote_exists.return_value = outcome
    assert compare("eq", ConcreteProvider("acme", mock_versioner).remote_exists("repo"), expected)


def test_remote_exists_valid_queries_repository_url(mock_versioner) -> None:
    """The versioner is asked about the repository URL."""
    ConcreteProvider("acme", mock_versioner).remote_exists("repo")
    mock_versioner.remote_exists.assert_called_once_with(_URL)


def test_remote_exists_valid_url_failure_is_false(mock_versioner) -> None:
    """A failure building the URL means the repository is not reachable."""
    provider = ConcreteProvider("acme", mock_versioner)
    provider.account_name = ""
    assert compare("eq", provider.remote_exists("repo"), False)  # noqa: FBT003
