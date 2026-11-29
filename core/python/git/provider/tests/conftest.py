"""Shared fixtures for the ``git.provider`` unit tests."""

from unittest.mock import create_autospec

import pytest

from git.provider.base import ProviderBase
from git.provider.utils import FileInfo
from git.versioner import VersionerBase
from storage.base import StorageBase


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


# --- storage_provider ---
@pytest.fixture
def mock_storage():
    """Provide a strict mock of the object storage backend (no ``exists`` method).

    Replaces: nothing (autospec instance of ``storage.base.StorageBase``).
    Kind: mock.
    Behaviour: every method returns an autospec default.
    Not exercised: real downloads and reads.
    Scope: function (calls are asserted per test).
    """
    return create_autospec(StorageBase, spec_set=True, instance=True)


@pytest.fixture
def make_exists_storage():
    """Provide a factory of storage fakes exposing an ``exists`` method.

    Replaces: nothing.
    Kind: fake.
    Behaviour: ``make_exists_storage(outcome)`` returns an object whose ``exists(key)``
        records the key in ``calls`` then returns ``outcome``, or raises it when it is an exception.
    Not exercised: real object lookup.
    Scope: function.
    """

    class _ExistsStorage:
        def __init__(self, outcome: object) -> None:
            self.outcome = outcome
            self.calls: list[str] = []

        def exists(self, key: str) -> object:
            self.calls.append(key)
            if isinstance(self.outcome, Exception):
                raise self.outcome
            return self.outcome

    return _ExistsStorage


@pytest.fixture
def mock_build_object_key(mocker):
    """Provide a stub of the object-key builder used by the storage provider.

    Replaces: git.provider.storage_provider.build_object_key.
    Kind: mock.
    Behaviour: returns ``"object/key"``.
    Not exercised: real key formatting.
    Scope: function.
    """
    mock = mocker.patch("git.provider.storage_provider.build_object_key", autospec=True)
    mock.return_value = "object/key"
    return mock


@pytest.fixture
def mock_build_latest_description_key(mocker):
    """Provide a stub of the description-key builder used by the storage provider.

    Replaces: git.provider.storage_provider.build_latest_description_key.
    Kind: mock.
    Behaviour: returns ``"description/key"``.
    Not exercised: real key formatting.
    Scope: function.
    """
    mock = mocker.patch("git.provider.storage_provider.build_latest_description_key", autospec=True)
    mock.return_value = "description/key"
    return mock


@pytest.fixture
def mock_product(mocker):
    """Provide a strict mock of the ``Product`` model used to parse descriptions.

    Replaces: git.provider.storage_provider.Product.
    Kind: mock.
    Behaviour: ``Product.from_json`` returns a mock whose ``build`` is a mock value.
    Not exercised: real JSON parsing and validation.
    Scope: function.
    """
    return mocker.patch("git.provider.storage_provider.Product", autospec=True)


@pytest.fixture
def mock_storage_log(mocker):
    """Provide a mock of the storage provider logger.

    Replaces: git.provider.storage_provider.log.
    Kind: mock.
    Behaviour: records log calls, emits nothing.
    Not exercised: real log output.
    Scope: function.
    """
    return mocker.patch("git.provider.storage_provider.log", autospec=True)
