"""Shared fixtures for the ``git.provider`` unit tests."""

from unittest.mock import create_autospec

import pytest

from git.provider.base import ProviderBase
from git.provider.utils import FileInfo
from git.versioner import VersionerBase


# --- provider_mixin / bitbucket_provider / github_provider ---
@pytest.fixture
def mock_versioner() -> VersionerBase:
    """Provide a strict mock of the git versioner used by plain-git providers.

    Replaces: nothing (autospec instance of ``git.versioner.VersionerBase``).
    Kind: mock.
    Behaviour: every method returns an autospec default; ``_get_auth`` returns
        ``None`` so HTTPS URLs are built.
    Not exercised: real clone, checkout and remote lookups.
    Scope: function (calls are asserted per test).
    """
    versioner = create_autospec(VersionerBase, spec_set=True, instance=True)
    versioner._get_auth.return_value = None
    return versioner


# --- branch_resolver / selector_provider ---
@pytest.fixture
def mock_provider() -> ProviderBase:
    """Provide a strict mock of a repository provider.

    Replaces: nothing (autospec instance of ``git.provider.base.ProviderBase``).
    Kind: mock.
    Behaviour: ``clone_and_checkout`` succeeds, ``remote_exists`` returns a
        mock value, ``get_name`` returns a mock value.
    Not exercised: real cloning of any provider.
    Scope: function (calls are asserted per test).
    """
    return create_autospec(ProviderBase, spec_set=True, instance=True)


# --- utils ---
@pytest.fixture
def make_file_info() -> FileInfo:
    """Provide a FileInfo built from fixed values.

    Replaces: nothing.
    Kind: data.
    Behaviour: product ``test_product`` on host ``nexus.example.com``, repository ``raw``, branch ``master``.
    Not exercised: nothing hidden (pure dataclass).
    Scope: function.
    """
    return FileInfo(name="test_product", host="nexus.example.com", repository="raw", branch="master")


# --- selector_provider ---
@pytest.fixture
def mock_clone_with_branch_fallback(mocker):
    """Provide a strict mock of the branch-fallback clone used by the selector.

    Replaces: git.provider.selector_provider.clone_with_branch_fallback.
    Kind: mock.
    Behaviour: returns ``"main"`` (the branch used).
    Not exercised: real branch fallback and provider cloning.
    Scope: function (calls are asserted per test).
    """
    mock = mocker.patch("git.provider.selector_provider.clone_with_branch_fallback", autospec=True)
    mock.return_value = "main"
    return mock


@pytest.fixture
def mock_get_branches_to_try(mocker):
    """Provide a strict mock of the branch-ordering helper used by the selector.

    Replaces: git.provider.selector_provider.get_branches_to_try.
    Kind: stub.
    Behaviour: returns ``["main"]``.
    Not exercised: real branch ordering and de-duplication.
    Scope: function.
    """
    mock = mocker.patch("git.provider.selector_provider.get_branches_to_try", autospec=True)
    mock.return_value = ["main"]
    return mock


@pytest.fixture
def mock_selector_log(mocker):
    """Provide a mock of the selector module logger.

    Replaces: git.provider.selector_provider.log.
    Kind: mock.
    Behaviour: records log calls, emits nothing.
    Not exercised: real log output.
    Scope: function.
    """
    return mocker.patch("git.provider.selector_provider.log", autospec=True)
