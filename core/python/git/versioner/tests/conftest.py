"""Fixtures shared by the versioner unit tests."""

from collections.abc import Callable

import pytest
from pytest_mock import MockerFixture

from git.versioner.base import VersionerBase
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
