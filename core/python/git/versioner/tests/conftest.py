"""Fixtures shared by the versioner unit tests."""

from collections.abc import Callable

import pytest
from dulwich.ignore import IgnoreFilterManager
from dulwich.refs import RefsContainer
from dulwich.repo import Repo
from pytest_mock import MockerFixture

from git.auth_protocol import GitAuthProtocol
from git.versioner.base import VersionerBase
from git.versioner.dulwich_versioner import DulwichVersioner
from git.versioner.str_repr_mixin import StrReprMixin


# --- str_repr_mixin ---
@pytest.fixture
def make_str_repr_versioner() -> Callable[[object], StrReprMixin]:
    """Build a concrete StrReprMixin subclass instance with a canned auth.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``_get_auth`` returns the auth given to the factory; the abstract
        methods of ``VersionerBase`` are cleared so the class can be instantiated.
    Not exercised: every other ``VersionerBase`` operation.
    Scope: function (cheap, built per test).
    """

    def _make(auth: object) -> StrReprMixin:
        class FakeVersioner(StrReprMixin):
            def _get_auth(self) -> object:
                return auth

        FakeVersioner.__abstractmethods__ = frozenset()
        return FakeVersioner()

    return _make


# --- factory ---
@pytest.fixture
def mock_add_versioner(mocker: MockerFixture):
    """Mock of ``add_versioner`` returning a strict VersionerBase mock.

    Replaces: git.versioner.factory.add_versioner.
    Kind: mock.
    Behaviour: returns an autospec'd ``VersionerBase`` instance (``remote_url``
        returns an empty string until a test overrides it).
    Not exercised: the real versioner construction.
    Scope: function (call history is asserted per test).
    """
    mock = mocker.patch("git.versioner.factory.add_versioner", autospec=True)
    mock.return_value = mocker.create_autospec(VersionerBase, spec_set=True, instance=True)
    return mock


@pytest.fixture
def mock_add_auth_for_url(mocker: MockerFixture):
    """Mock of ``add_auth_for_url`` returning the string ``"AUTH"``.

    Replaces: git.versioner.factory.add_auth_for_url.
    Kind: mock.
    Behaviour: returns ``"AUTH"`` whatever the URL.
    Not exercised: URL-based auth selection.
    Scope: function (call history is asserted per test).
    """
    return mocker.patch("git.versioner.factory.add_auth_for_url", autospec=True, return_value="AUTH")


# --- dulwich_versioner ---
@pytest.fixture
def versioner() -> DulwichVersioner:
    """Provide a DulwichVersioner without authentication.

    Replaces: nothing.
    Kind: data.
    Behaviour: a real versioner built with the default author and no auth.
    Not exercised: authenticated remote operations.
    Scope: function (cheap, built per test).
    """
    return DulwichVersioner()


@pytest.fixture
def mock_auth(mocker: MockerFixture):
    """Provide a strict mock of the git authentication.

    Replaces: git.auth_protocol.GitAuthProtocol (instance).
    Kind: mock.
    Behaviour: ``remote_kwargs()`` returns ``{"username": "user", "password": "pass"}``.
    Not exercised: real credential discovery.
    Scope: function (call history is asserted per test).
    """
    auth = mocker.create_autospec(GitAuthProtocol, spec_set=True, instance=True)
    auth.remote_kwargs.return_value = {"username": "user", "password": "pass"}
    return auth


@pytest.fixture
def mock_repo(mocker: MockerFixture):
    """Provide a strict mock of an opened dulwich repository.

    Replaces: dulwich.repo.Repo (instance).
    Kind: mock.
    Behaviour: ``path`` is ``"/repo"``, ``bare`` is False, ``object_store`` is a sentinel and ``refs`` is a strict
        ``RefsContainer`` mock; every method returns a bare mock until a test sets it.
    Not exercised: real object store, index and ref handling.
    Scope: function (call history is asserted per test).
    """
    repo = mocker.create_autospec(Repo, instance=True)
    repo.path = "/repo"
    repo.bare = False
    repo.object_store = mocker.sentinel.object_store
    repo.refs = mocker.create_autospec(RefsContainer, spec_set=True, instance=True)
    return repo


@pytest.fixture
def stub_repository(mocker: MockerFixture, mock_repo):
    """Make the versioner open ``mock_repo`` whatever the path.

    Replaces: git.versioner.dulwich_versioner.DulwichVersioner._get_repository.
    Kind: stub.
    Behaviour: returns ``mock_repo``; the path is not checked.
    Not exercised: path validation and ``Repo`` construction.
    Scope: function (patch undone at teardown).
    """
    return mocker.patch.object(DulwichVersioner, "_get_repository", autospec=True, return_value=mock_repo)


@pytest.fixture
def mock_porcelain(mocker: MockerFixture):
    """Provide a strict mock of the dulwich porcelain module as used by the versioner.

    Replaces: git.versioner.dulwich_versioner.porcelain.
    Kind: mock.
    Behaviour: every function returns a bare mock until a test sets it.
    Not exercised: every real git operation.
    Scope: function (call history is asserted per test).
    """
    return mocker.patch("git.versioner.dulwich_versioner.porcelain", autospec=True)


@pytest.fixture
def mock_ignore_manager(mocker: MockerFixture):
    """Provide a strict mock of the gitignore matcher.

    Replaces: dulwich.ignore.IgnoreFilterManager (instance).
    Kind: stub.
    Behaviour: nothing is ignored and no directory can be pruned.
    Not exercised: real gitignore pattern matching.
    Scope: function (tests override ``is_ignored``).
    """
    manager = mocker.create_autospec(IgnoreFilterManager, spec_set=True, instance=True)
    manager.is_ignored.return_value = False
    manager.may_prune_directory.return_value = False
    return manager

