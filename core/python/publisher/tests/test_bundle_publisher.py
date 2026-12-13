"""Tests for publisher.bundle_publisher module."""


from publisher.bundle_publisher import BundlePublisher
from utils.utils_for_unit_tests import compare


def test_publish_valid_writes_bundle_json_to_storage(mock_storage, bundle) -> None:
    BundlePublisher(storage=mock_storage).publish(bundle)
    mock_storage.set.assert_called_once_with("core-2025.1.0000.json", bundle.model_dump_json())


def test_publish_valid_content_is_bundle_json(mock_storage, bundle) -> None:
    BundlePublisher(storage=mock_storage).publish(bundle)
    assert compare("in", '"name":"core"', mock_storage.set.call_args.args[1])
