"""Shared fixtures for the factory package tests."""

import pytest
from pytest_mock import MockerFixture


# --- loader ---
@pytest.fixture
def mock_factory_function(mocker: MockerFixture):
    """Provide a strict mock of ``factory_function`` used by loader factories.

    Replaces: utils.factory.loader.factory_function.
    Kind: mock.
    Behaviour: returns a callable class mock whose instances are canned.
    Not exercised: real importlib lookup of the module and attribute.
    Scope: function (mock state must not leak between tests).
    """
    return mocker.patch("utils.factory.loader.factory_function", autospec=True)


@pytest.fixture
def mock_build_module_name(mocker: MockerFixture):
    """Provide a strict mock of ``build_module_name`` used by loader factories.

    Replaces: utils.factory.loader.build_module_name.
    Kind: stub.
    Behaviour: returns the fixed module name ``mod_pkg``.
    Not exercised: real naming convention of utils.factory.utils.
    Scope: function (mock state must not leak between tests).
    """
    return mocker.patch(
        "utils.factory.loader.build_module_name", autospec=True, return_value="mod_pkg"
    )


@pytest.fixture
def mock_build_class_name(mocker: MockerFixture):
    """Provide a strict mock of ``build_class_name`` used by loader factories.

    Replaces: utils.factory.loader.build_class_name.
    Kind: stub.
    Behaviour: returns the fixed class name ``ModPkg``.
    Not exercised: real naming convention of utils.factory.utils.
    Scope: function (mock state must not leak between tests).
    """
    return mocker.patch(
        "utils.factory.loader.build_class_name", autospec=True, return_value="ModPkg"
    )
