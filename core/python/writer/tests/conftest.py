"""Shared fixtures for the writer tests."""

from pathlib import Path
from unittest.mock import create_autospec

import pytest
from pytest_mock import MockerFixture


# --- text_writer ---
@pytest.fixture
def mock_path(mocker: MockerFixture) -> Path:
    """Provide the Path returned by ``ensure_file_path`` in ``writer.text_writer``.

    Replaces: writer.text_writer.ensure_file_path.
    Kind: mock.
    Behaviour: ``ensure_file_path`` returns an autospec Path whose ``write_text`` records its call.
    Not exercised: parent directory creation and the real file write.
    Scope: function (mocks are per test).

    Returns:
        The autospec Path instance.

    """
    path = create_autospec(Path, instance=True, spec_set=True)
    mocker.patch("writer.text_writer.ensure_file_path", autospec=True, return_value=path)
    return path
