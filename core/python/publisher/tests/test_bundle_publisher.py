"""Tests for publisher.bundle_publisher module."""

import pytest

from publisher.bundle_publisher import BundlePublisher
from utils.bundle import Bundle
from utils.utils_for_unit_tests import compare
from utils.version import Version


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


def test_publish_valid_writes_bundle_json_to_storage(mock_storage, bundle) -> None:
    BundlePublisher(storage=mock_storage).publish(bundle)
    mock_storage.set.assert_called_once_with("core-2025.1.0000.json", bundle.model_dump_json())


def test_publish_valid_content_is_bundle_json(mock_storage, bundle) -> None:
    BundlePublisher(storage=mock_storage).publish(bundle)
    assert compare("in", '"name":"core"', mock_storage.set.call_args.args[1])
