"""Tests for the branch_resolver module."""

from pathlib import Path

import pytest

from git.provider.branch_resolver import (
    _is_branch_not_found_error,
    clone_with_branch_fallback,
    get_branches_to_try,
)
from git.provider.errors import ProviderError
from utils.utils_for_unit_tests import compare

_TARGET = Path("/tmp/test")  # noqa: S108 - never touched, providers are mocked


@pytest.mark.parametrize(
    ("configured", "branch", "expected"),
    [
        pytest.param(["main", "dev"], "master", ["master", "main", "dev"], id="requested_first"),
        pytest.param(["main", "dev"], None, ["main", "dev"], id="no_request_uses_configured"),
        pytest.param(["master", "dev"], "master", ["master", "dev"], id="deduplicated"),
        pytest.param([], "master", ["master"], id="no_configured_with_request"),
        pytest.param([], None, [], id="nothing"),
    ],
)
def test_get_branches_to_try_valid_orders_branches(configured: list[str], branch: str | None, expected: list[str]) -> None:
    """The requested branch comes first, then the unique fallbacks."""
    assert compare("eq", get_branches_to_try(configured, branch), expected)


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Version 'x' NOT FOUND", True),
        ("bad Branch", True),
        ("unknown version", True),
        ("Connection refused", False),
    ],
)
def test_isbranchnotfounderror_valid_matches_keywords(message: str, expected: bool) -> None:  # noqa: FBT001
    """Messages mentioning not found, branch or version are retryable."""
    assert compare("eq", _is_branch_not_found_error(ProviderError(message)), expected)


def test_clonewithbranchfallback_valid_returns_first_successful_branch(mock_provider) -> None:
    """The first branch that succeeds is returned."""
    assert compare("eq", clone_with_branch_fallback(mock_provider, "repo", _TARGET, ["main", "master"]), "main")


def test_clonewithbranchfallback_valid_passes_branch_and_commit(mock_provider) -> None:
    """The branch and commit are forwarded to the provider."""
    clone_with_branch_fallback(mock_provider, "repo", _TARGET, ["main", "master"], commit_id="abc")
    mock_provider.clone_and_checkout.assert_called_once_with("repo", _TARGET, branch="main", commit_id="abc")


def test_clonewithbranchfallback_valid_falls_back_on_branch_not_found(mock_provider) -> None:
    """A not-found failure moves on to the next branch."""
    mock_provider.clone_and_checkout.side_effect = [ProviderError("Version 'main' not found"), None]
    assert compare("eq", clone_with_branch_fallback(mock_provider, "repo", _TARGET, ["main", "master"]), "master")


def test_clonewithbranchfallback_invalid_unrelated_error_not_retried(mock_provider) -> None:
    """A non branch-related error is raised at once, without trying the next branch."""
    mock_provider.clone_and_checkout.side_effect = [ProviderError("Connection refused"), None]
    with pytest.raises(ProviderError, match="Connection refused"):
        clone_with_branch_fallback(mock_provider, "repo", _TARGET, ["main", "master"])


def test_clonewithbranchfallback_invalid_last_branch_error_propagates(mock_provider) -> None:
    """When every branch is missing, the last error is raised."""
    mock_provider.clone_and_checkout.side_effect = ProviderError("Version 'master' not found")
    with pytest.raises(ProviderError, match="Version 'master' not found"):
        clone_with_branch_fallback(mock_provider, "repo", _TARGET, ["main", "master"])


def test_clonewithbranchfallback_valid_empty_branches_returns_empty(mock_provider) -> None:
    """Without branches the provider default is used and '' returned."""
    assert compare("eq", clone_with_branch_fallback(mock_provider, "repo", _TARGET, []), "")


def test_clonewithbranchfallback_valid_empty_branches_plain_clone(mock_provider) -> None:
    """Without branches a plain clone with the commit is done."""
    clone_with_branch_fallback(mock_provider, "repo", _TARGET, [], commit_id="abc")
    mock_provider.clone_and_checkout.assert_called_once_with("repo", _TARGET, commit_id="abc")


def test_clonewithbranchfallback_invalid_deferred_error_raised_after_loop(mock_provider, mocker) -> None:
    """An error returned (not raised) for the last branch is raised once the loop ends."""
    mocker.patch("git.provider.branch_resolver._attempt_clone_branch", autospec=True, return_value=ProviderError("deferred"))
    with pytest.raises(ProviderError, match="deferred"):
        clone_with_branch_fallback(mock_provider, "repo", _TARGET, ["main"])
