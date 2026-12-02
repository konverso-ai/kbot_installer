"""Tests for publisher package exports."""

import pytest

import publisher
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize("name", ["create_publisher", "PublisherBase"])
def test_init_valid_exports_public_name(name: str) -> None:
    assert compare("in", name, publisher.__all__)
