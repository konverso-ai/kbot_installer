"""Tests for writer.factory module."""

from unittest.mock import sentinel

from utils.utils_for_unit_tests import compare
from writer.factory import add_writer


def test_addwriter_valid_returns_factory_object(mocker) -> None:
    """It returns the object built by factory_object."""
    mocker.patch("writer.factory.factory_object", autospec=True, return_value=sentinel.writer)

    assert compare("is", add_writer("text"), sentinel.writer)


def test_addwriter_valid_calls_factory_object_with_writer_package(mocker) -> None:
    """It asks factory_object for the writer package with the given kwargs."""
    mock_factory = mocker.patch("writer.factory.factory_object", autospec=True)

    add_writer("text", encoding="utf-8")

    mock_factory.assert_called_once_with("text", "writer", encoding="utf-8")
