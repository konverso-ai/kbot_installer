"""Fixtures shared by the versioner unit tests."""

from collections.abc import Callable

import pytest
from dulwich.ignore import IgnoreFilterManager
from dulwich.index import Index
from dulwich.objects import Blob, Tag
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


@pytest.fixture
def mock_factory_method(mocker: MockerFixture):
    """Mock of ``factory_method`` returning the string ``"VERSIONER"``.

    Replaces: git.versioner.factory.factory_method.
    Kind: mock.
    Behaviour: returns ``"VERSIONER"``.
    Not exercised: dynamic module import of the versioner.
    Scope: function (call history is asserted per test).
    """
    return mocker.patch("git.versioner.factory.factory_method", autospec=True, return_value="VERSIONER")


@pytest.fixture
def mock_add_credentials(mocker: MockerFixture):
    """Mock of ``add_credentials`` returning credentials with canned auth kwargs.

    Replaces: git.versioner.factory.add_credentials.
    Kind: stub.
    Behaviour: the returned credentials' ``auth_kwargs()`` returns the dict held in
        ``mock.credentials.auth_kwargs.return_value`` (empty until a test sets it).
    Not exercised: reading provider credentials from the environment.
    Scope: function (call history is asserted per test).
    """
    mock = mocker.patch("git.versioner.factory.add_credentials", autospec=True)
    mock.credentials = mocker.NonCallableMagicMock(spec_set=["auth_kwargs"])
    mock.credentials.auth_kwargs.return_value = {}
    mock.return_value = mock.credentials
    return mock


@pytest.fixture
def make_tag(mocker: MockerFixture):
    """Build an annotated tag mock pointing at a given commit id.

    Replaces: dulwich.objects.Tag (instance).
    Kind: data.
    Behaviour: ``object`` is ``(Commit, commit_id)``.
    Not exercised: real tag parsing.
    Scope: function (cheap factory).
    """

    def _make(commit_id: bytes):
        tag = mocker.create_autospec(Tag, instance=True)
        tag.object = (None, commit_id)
        return tag

    return _make

@pytest.fixture
def mock_blob(mocker: MockerFixture, mock_repo):
    """Make ``mock_repo[blob_id]`` return a blob holding ``b"data"``.

    Replaces: dulwich.objects.Blob (instance).
    Kind: stub.
    Behaviour: ``data`` is ``b"data"``.
    Not exercised: real object storage.
    Scope: function (cheap).
    """
    blob = mocker.create_autospec(Blob, instance=True)
    blob.data = b"data"
    mock_repo.__getitem__.return_value = blob
    return blob

@pytest.fixture
def mock_index(mocker: MockerFixture, mock_repo):
    """Provide a strict mock of the repository index, returned by ``mock_repo.open_index``.

    Replaces: dulwich.index.Index (instance).
    Kind: mock.
    Behaviour: entries can be deleted and written; nothing is stored.
    Not exercised: real index file handling.
    Scope: function (call history is asserted per test).
    """
    index = mocker.create_autospec(Index, spec_set=True, instance=True)
    mock_repo.open_index.return_value = index
    return index

@pytest.fixture
def pullable(mock_repo, mock_porcelain):
    """Set ``mock_repo`` up for a pull of ``origin/main`` onto the checked-out ``main``.

    Replaces: nothing (configures ``mock_repo`` and ``mock_porcelain``).
    Kind: stub.
    Behaviour: the remote branch exists, HEAD is on ``main`` at ``b"old"`` then ``b"new"``,
        and the merge reports no conflict.
    Not exercised: the real fetch and merge.
    Scope: function (mutable mocks).
    """
    mock_repo.get_refs.return_value = {b"refs/remotes/origin/main": b"x"}
    mock_repo.refs.follow.return_value = ([b"HEAD", b"refs/heads/main"], b"old")
    mock_repo.head.side_effect = [b"old", b"new"]
    mock_porcelain.merge.return_value = (None, [])
    return mock_repo

@pytest.fixture
def stub_clean_target(mocker: MockerFixture):
    """Skip the clone target cleanup.

    Replaces: git.versioner.dulwich_versioner.DulwichVersioner._ensure_clean_clone_target.
    Kind: stub.
    Behaviour: does nothing.
    Not exercised: removal of an existing target.
    Scope: function (patch undone at teardown).
    """
    return mocker.patch.object(DulwichVersioner, "_ensure_clean_clone_target", autospec=True)

@pytest.fixture
def mock_pull_steps(mocker: MockerFixture):
    """Mock the stash, pull and stash-restore steps used by ``safe_pull``.

    Replaces: DulwichVersioner.stash, DulwichVersioner.pull, DulwichVersioner._apply_stash_at.
    Kind: mock.
    Behaviour: ``stash`` returns True, ``pull`` returns ``PullResult(new_commit_id="n")``.
    Not exercised: real stashing, fetching and merging.
    Scope: function (call history is asserted per test).
    """
    steps = mocker.MagicMock()
    steps.stash = mocker.patch.object(DulwichVersioner, "stash", autospec=True, return_value=True)
    steps.pull = mocker.patch.object(
        DulwichVersioner, "pull", autospec=True, return_value=PullResult(new_commit_id="n")
    )
    steps.apply = mocker.patch.object(DulwichVersioner, "_apply_stash_at", autospec=True)
    return steps
