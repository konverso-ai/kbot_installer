"""Tests for publisher.factory module."""

from unittest.mock import NonCallableMagicMock

from publisher.factory import create_publisher
from utils.utils_for_unit_tests import compare


def test_createpublisher_valid_returns_factory_object(mocker) -> None:
    created = NonCallableMagicMock(spec_set=["publish"])
    mocker.patch("publisher.factory.factory_object", autospec=True, return_value=created)
    assert compare("is", create_publisher("bundle"), created)


def test_createpublisher_valid_delegates_to_factory_object(mocker) -> None:
    mock_factory = mocker.patch("publisher.factory.factory_object", autospec=True)
    storage = NonCallableMagicMock(spec_set=["set"])
    create_publisher("bundle", storage=storage)
    mock_factory.assert_called_once_with("bundle", "publisher", storage=storage)
