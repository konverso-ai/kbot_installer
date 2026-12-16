"""Shared fixtures for the ``utils.product`` unit tests."""

import pytest
from pytest_mock import MockerFixture, MockType

# --- product ---


@pytest.fixture
def mock_add_writer(mocker: MockerFixture) -> MockType:
    """Provide an autospec mock of the writer factory used by ``Product.export``.

    Replaces: utils.product.product.add_writer.
    Kind: mock.
    Behaviour: ``add_writer`` returns an auto-created writer mock whose ``write`` records calls; nothing is written.
    Not exercised: the real text writer and filesystem output.
    Scope: function (stateless, rebuilt per test).

    Returns:
        The patched ``add_writer`` mock.

    """
    return mocker.patch("utils.product.product.add_writer", autospec=True)
