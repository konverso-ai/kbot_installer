"""Tests for utils.factory package exports."""

import pytest

from utils import factory
from utils.factory import loader
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    "name",
    ["factory_class", "factory_function", "factory_method", "factory_object"],
)
def test_factory_valid_reexports_loader_function(name) -> None:
    assert compare("is", getattr(factory, name), getattr(loader, name))


def test_factory_valid_all_lists_public_functions() -> None:
    assert compare(
        "eq",
        sorted(factory.__all__),
        ["factory_class", "factory_function", "factory_method", "factory_object"],
    )
