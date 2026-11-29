"""Fixtures shared by the publisher tests."""

import pytest
from unittest.mock import create_autospec

from storage.base import StorageBase


# --- bundle_publisher ---
@pytest.fixture
def mock_storage():
    """Provide a strict mock of the storage backend.

    Replaces: nothing (injected into BundlePublisher).
    Kind: mock.
    Behaviour: every StorageBase method records its calls and returns a mock.
    Not exercised: real persistence of the stored content.
    Scope: function (a fresh call history per test).
    """
    return create_autospec(StorageBase, instance=True, spec_set=True)
