"""Tests for utils.product package exports."""

import pytest

import utils.product as product_package
from utils.product.build import Build
from utils.product.categories import Categories
from utils.product.category import Category
from utils.product.loc_display_mapper import LocDisplayMapper
from utils.product.loc_mapper import LocMapper
from utils.product.parent import Parent
from utils.product.parents import Parents
from utils.product.product import Product
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    "name, expected",
    [
        ("Build", Build),
        ("Categories", Categories),
        ("Category", Category),
        ("LocDisplayMapper", LocDisplayMapper),
        ("LocMapper", LocMapper),
        ("Parent", Parent),
        ("Parents", Parents),
        ("Product", Product),
    ],
)
def test_init_valid_reexports_models(name: str, expected: type) -> None:
    assert compare("is", getattr(product_package, name), expected)


@pytest.mark.parametrize(
    "name",
    [
        "Build",
        "Categories",
        "Category",
        "LocDisplayMapper",
        "LocMapper",
        "Parent",
        "Parents",
        "Product",
    ],
)
def test_init_valid_lists_name_in_all(name: str) -> None:
    assert compare("in", name, product_package.__all__)
