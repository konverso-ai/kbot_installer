"""Shared fixtures for the ``auth.http`` tests."""

import pytest

from auth.http.basic_auth import BasicAuth


# --- factory ---
@pytest.fixture
def mock_build_module_name(mocker: pytest.MonkeyPatch):
    """Provide a mock of ``build_module_name`` used by ``auth.http.factory``.

    Replaces: auth.http.factory.build_module_name.
    Kind: mock.
    Behaviour: returns ``"basic_auth"``.
    Not exercised: the real naming convention.
    Scope: function.
    """
    return mocker.patch(
        "auth.http.factory.build_module_name", autospec=True, return_value="basic_auth"
    )


@pytest.fixture
def mock_build_class_name(mocker: pytest.MonkeyPatch):
    """Provide a mock of ``build_class_name`` used by ``auth.http.factory``.

    Replaces: auth.http.factory.build_class_name.
    Kind: mock.
    Behaviour: returns ``"BasicAuth"``.
    Not exercised: the real naming convention.
    Scope: function.
    """
    return mocker.patch(
        "auth.http.factory.build_class_name", autospec=True, return_value="BasicAuth"
    )


@pytest.fixture
def mock_factory_function(mocker: pytest.MonkeyPatch):
    """Provide a mock of ``factory_function`` used by ``auth.http.factory``.

    Replaces: auth.http.factory.factory_function.
    Kind: mock.
    Behaviour: returns a mocked ``BasicAuth`` class whose instances are auto-generated.
    Not exercised: dynamic module import.
    Scope: function.
    """
    mock = mocker.patch("auth.http.factory.factory_function", autospec=True)
    mock.return_value = mocker.create_autospec(BasicAuth)
    return mock
