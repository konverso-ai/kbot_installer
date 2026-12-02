"""Fixtures shared by the publisher tests."""

from unittest.mock import create_autospec

import pytest

from storage.base import StorageBase
from utils.bundle import Bundle
from utils.version import Version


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


# --- bundle_publisher ---
@pytest.fixture
def bundle() -> Bundle:
    """Provide an empty bundle named core at version 2025.01.

    Replaces: nothing.
    Kind: data.
    Behaviour: a valid Bundle without products.
    Not exercised: bundle contents.
    Scope: function (cheap to build).
    """
    return Bundle(
        name="core",
        version=Version.parse("2025.01"),
        created_by="tester",
        created_on="2025-01-01",
        created_from="local",
        timestamp="2025-01-01T00:00:00",
        versions=[],
    )
