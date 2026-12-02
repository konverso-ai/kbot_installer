"""Tests for utils.product.product module."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from pytest_mock import MockType

from utils.product.build import Build
from utils.product.categories import Categories
from utils.product.loc_display_mapper import LocDisplayMapper
from utils.product.loc_mapper import LocMapper
from utils.product.parents import Parents
from utils.product.product import Product
from utils.utils_for_unit_tests import compare
from utils.version import Version

BUILD = Build(timestamp="ts", branch="main", commit="abc")


# --- construction ---


@pytest.mark.parametrize(
    "field, expected",
    [
        ("name", "demo"),
        ("version", Version.empty()),
        ("doc", None),
        ("build", None),
        ("date", ""),
        ("type", "solution"),
        ("parents", None),
        ("categories", None),
        ("license", None),
        ("display", None),
    ],
)
def test_product_valid_defaults(field: str, expected: object) -> None:
    assert compare("eq", getattr(Product(name="demo"), field), expected)


def test_product_invalid_requires_name() -> None:
    with pytest.raises(ValidationError, match="name"):
        Product()  # type: ignore[call-arg]


# --- validators ---


@pytest.mark.parametrize(
    "value, expected",
    [
        pytest.param("1.2.3", Version("1.2.3"), id="string"),
        pytest.param(None, Version.empty(), id="none"),
    ],
)
def test_product_valid_parses_version(value: object, expected: Version) -> None:
    assert compare("eq", Product(name="demo", version=value).version, expected)


def test_product_valid_keeps_version_instance() -> None:
    version = Version("1.2.3")
    assert compare("is", Product(name="demo", version=version).version, version)


@pytest.mark.parametrize(
    "value, expected",
    [
        pytest.param("ts", Build(timestamp="ts", branch="", commit=""), id="string"),
        pytest.param({"timestamp": "ts", "branch": "main", "commit": "abc"}, BUILD, id="dict"),
    ],
)
def test_product_valid_parses_build(value: object, expected: Build) -> None:
    assert compare("eq", Product(name="demo", build=value).build, expected)


@pytest.mark.parametrize(
    "value",
    [
        pytest.param(["p1", "p2"], id="names"),
        pytest.param({"parent": [{"@name": "p1"}, {"@name": "p2"}]}, id="dict"),
    ],
)
def test_product_valid_parses_parents(value: object) -> None:
    assert compare("eq", Product(name="demo", parents=value).parent_names, ["p1", "p2"])


@pytest.mark.parametrize(
    "value",
    [
        pytest.param(["c1", "c2"], id="names"),
        pytest.param({"category": [{"@name": "c1"}, {"@name": "c2"}]}, id="dict"),
    ],
)
def test_product_valid_parses_categories(value: object) -> None:
    assert compare("eq", Product(name="demo", categories=value).category_names, ["c1", "c2"])


# --- properties ---


@pytest.mark.parametrize(
    "kwargs, expected",
    [
        pytest.param({}, [], id="none"),
        pytest.param({"parents": Parents(parent=[])}, [], id="empty"),
        pytest.param({"parents": ["p1"]}, ["p1"], id="names"),
    ],
)
def test_parentnames_valid_lists_names(kwargs: dict, expected: list[str]) -> None:
    assert compare("eq", Product(name="demo", **kwargs).parent_names, expected)


@pytest.mark.parametrize(
    "kwargs, expected",
    [
        pytest.param({}, [], id="none"),
        pytest.param({"categories": Categories(category=[])}, [], id="empty"),
        pytest.param({"categories": ["c1"]}, ["c1"], id="names"),
    ],
)
def test_categorynames_valid_lists_names(kwargs: dict, expected: list[str]) -> None:
    assert compare("eq", Product(name="demo", **kwargs).category_names, expected)


@pytest.mark.parametrize(
    "doc, expected",
    [
        pytest.param(None, [], id="none"),
        pytest.param("", [], id="empty"),
        pytest.param(" a.md, b.md ,, c.md", ["a.md", "b.md", "c.md"], id="split"),
    ],
)
def test_docslist_valid_splits_and_strips(doc: str | None, expected: list[str]) -> None:
    assert compare("eq", Product(name="demo", doc=doc).docs_list, expected)


@pytest.mark.parametrize(
    "build, expected",
    [
        pytest.param(None, None, id="no-build"),
        pytest.param(Build(), None, id="empty-timestamp"),
        pytest.param(BUILD, "ts", id="set"),
    ],
)
def test_buildtimestamp_valid_returns_timestamp(build: Build | None, expected: str | None) -> None:
    assert compare("eq", Product(name="demo", build=build).build_timestamp, expected)


def test_filepath_valid_uses_branch_name_commit() -> None:
    assert compare("eq", Product(name="demo", build=BUILD).file_path, Path("main/demo/demo_abc.json"))


def test_filepath_invalid_requires_build() -> None:
    with pytest.raises(ValueError, match="Build information is required"):
        _ = Product(name="demo").file_path


# --- from_xml / from_xml_file ---


@pytest.mark.parametrize(
    "xml, attribute, expected",
    [
        pytest.param('<product name="demo" version="1.2.3"/>', "name", "demo", id="name"),
        pytest.param(
            '<product name="demo" version="1.2.3"/>',
            "version",
            Version("1.2.3"),
            id="version",
        ),
        pytest.param(
            "<product name='d'><parents><parent name='p1'/><parent name='p2'/></parents></product>",
            "parent_names",
            ["p1", "p2"],
            id="parents",
        ),
        pytest.param(
            "<product name='d'><categories><category name='c1'/></categories></product>",
            "category_names",
            ["c1"],
            id="categories",
        ),
    ],
)
def test_fromxml_valid_parses_product(xml: str, attribute: str, expected: object) -> None:
    assert compare("eq", getattr(Product.from_xml(xml), attribute), expected)


@pytest.mark.parametrize(
    "xml, expected, match",
    [
        pytest.param("<product name='demo'>", ValueError, "Invalid XML content", id="malformed"),
        pytest.param("<other name='demo'/>", ValueError, "Root element must be 'product'", id="root"),
        pytest.param("<product version='1.0'/>", ValueError, "Product name is required", id="name"),
        pytest.param(
            "<product name='demo' version='not-a-version'/>",
            ValidationError,
            "version",
            id="other-validation-error",
        ),
    ],
)
def test_fromxml_invalid_raises(xml: str, expected: type[Exception], match: str) -> None:
    with pytest.raises(expected, match=match):
        Product.from_xml(xml)


def test_fromxmlfile_valid_reads_file(tmp_path: Path) -> None:
    xml_path = tmp_path / "product.xml"
    xml_path.write_text('<product name="demo"/>', encoding="utf-8")
    assert compare("eq", Product.from_xml_file(xml_path).name, "demo")


def test_fromxmlfile_invalid_missing_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="XML file not found"):
        Product.from_xml_file(tmp_path / "missing.xml")


# --- from_dict ---


@pytest.mark.parametrize(
    "data, attribute, expected",
    [
        pytest.param({"name": "d", "product_type": "bundle"}, "type", "bundle", id="product-type"),
        pytest.param(
            {"name": "d", "product_type": "bundle", "type": "solution"},
            "type",
            "solution",
            id="type-wins",
        ),
        pytest.param({"name": "d"}, "type", "solution", id="type-default"),
        pytest.param(
            {"name": "d", "license": "MIT", "license_info": "Apache-2.0"},
            "license",
            "MIT",
            id="license-wins",
        ),
        pytest.param({"name": "d", "license_info": "Apache-2.0"}, "license", "Apache-2.0", id="license-info"),
        pytest.param({"name": "d", "docs": ["a.md", "b.md"]}, "doc", "a.md,b.md", id="docs"),
        pytest.param({"name": "d", "docs": []}, "doc", None, id="docs-empty"),
        pytest.param(
            {"name": "d", "build_details": {"timestamp": "ts", "branch": "main", "commit": "abc"}},
            "build",
            BUILD,
            id="build-details",
        ),
        pytest.param(
            {
                "name": "d",
                "build": {"timestamp": "explicit"},
                "build_details": {"timestamp": "ts"},
            },
            "build_timestamp",
            "explicit",
            id="build-wins",
        ),
    ],
)
def test_fromdict_valid_normalizes_legacy_keys(data: dict, attribute: str, expected: object) -> None:
    assert compare("eq", getattr(Product.from_dict(data), attribute), expected)


def test_fromdict_invalid_requires_name() -> None:
    with pytest.raises(ValueError, match="Product name is required"):
        Product.from_dict({})


# --- from_json / from_json_file ---


@pytest.mark.parametrize(
    "content",
    [
        pytest.param(json.dumps({"name": "demo", "version": "1.0.0"}), id="string"),
        pytest.param({"name": "demo", "version": "1.0.0"}, id="dict"),
    ],
)
def test_fromjson_valid_parses_content(content: str | dict) -> None:
    product = Product.from_json(content)
    assert compare("eq", (product.name, product.version), ("demo", Version("1.0.0")))


@pytest.mark.parametrize(
    "content, expected, match",
    [
        pytest.param("not-json", ValueError, "Invalid JSON content", id="invalid-json"),
        pytest.param("[1, 2, 3]", TypeError, "Expected a JSON object", id="non-object"),
    ],
)
def test_fromjson_invalid_raises(content: str, expected: type[Exception], match: str) -> None:
    with pytest.raises(expected, match=match):
        Product.from_json(content)


def test_fromjsonfile_valid_reads_file(tmp_path: Path) -> None:
    json_path = tmp_path / "product.json"
    json_path.write_text(json.dumps({"name": "demo"}), encoding="utf-8")
    assert compare("eq", Product.from_json_file(json_path).name, "demo")


def test_fromjsonfile_invalid_missing_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="JSON file not found"):
        Product.from_json_file(tmp_path / "missing.json")


# --- merge ---

XML_FULL = dict(
    name="demo",
    version="1.0.0",
    doc="xml.md",
    date="2024-01-01",
    type="xml-type",
    license="XML-LICENSE",
    display=LocDisplayMapper(name=LocMapper(en="xml")),
    build=Build(timestamp="xml-ts", branch="xml-branch", commit="xml-commit"),
    parents=["xml-parent"],
    categories=["xml-cat"],
)
JSON_FULL = dict(
    name="demo",
    version="2.0.0",
    doc="json.md",
    date="2024-02-01",
    type="json-type",
    license="JSON-LICENSE",
    display=LocDisplayMapper(name=LocMapper(en="json")),
    build=Build(timestamp="json-ts", branch="json-branch", commit="json-commit"),
    parents=["json-parent"],
    categories=["json-cat"],
)


@pytest.mark.parametrize(
    "attribute",
    ["name", "version", "doc", "date", "type", "license", "display", "build", "parent_names", "category_names"],
)
def test_merge_valid_prefers_json_values(attribute: str) -> None:
    merged = Product.merge(Product(**XML_FULL), Product(**JSON_FULL))
    assert compare("eq", getattr(merged, attribute), getattr(Product(**JSON_FULL), attribute))


@pytest.mark.parametrize(
    "attribute",
    ["version", "doc", "date", "type", "license", "build", "parent_names", "category_names"],
)
def test_merge_valid_falls_back_to_xml_values(attribute: str) -> None:
    xml_product = Product(**XML_FULL)
    merged = Product.merge(xml_product, Product(name="demo", type=""))
    assert compare("eq", getattr(merged, attribute), getattr(xml_product, attribute))


def test_merge_invalid_name_mismatch() -> None:
    with pytest.raises(ValueError, match="Product names don't match"):
        Product.merge(Product(name="a"), Product(name="b"))


# --- to_xml ---


@pytest.mark.parametrize(
    "kwargs, fragment",
    [
        pytest.param({}, 'name="demo"', id="name"),
        pytest.param({"doc": "a.md"}, 'doc="a.md"', id="doc"),
        pytest.param({"build": BUILD}, 'build="ts"', id="build"),
        pytest.param({"parents": ["p1"]}, "<parents>", id="parents"),
        pytest.param({"parents": ["p1"]}, 'name="p1"', id="parent-name"),
        pytest.param({"categories": ["c1"]}, "<categories>", id="categories"),
        pytest.param({"categories": ["c1"]}, 'name="c1"', id="category-name"),
    ],
)
def test_toxml_valid_renders_fragment(kwargs: dict, fragment: str) -> None:
    assert compare("in", fragment, Product(name="demo", **kwargs).to_xml())


@pytest.mark.parametrize("fragment", ["<parents>", "<categories>", "doc=", "build="])
def test_toxml_valid_omits_empty_sections(fragment: str) -> None:
    assert compare("not_in", fragment, Product(name="demo").to_xml())


# --- to_json ---


@pytest.mark.parametrize(
    "key, expected",
    [
        ("name", "demo"),
        ("version", ""),
        ("date", ""),
        ("type", "solution"),
        ("parents", []),
        ("categories", []),
    ],
)
def test_tojson_valid_minimal_fields(key: str, expected: object) -> None:
    assert compare("eq", Product(name="demo").to_json()[key], expected)


@pytest.mark.parametrize("key", ["build", "license", "display", "doc"])
def test_tojson_valid_omits_unset_optional_fields(key: str) -> None:
    assert compare("not_in", key, Product(name="demo").to_json())


@pytest.mark.parametrize(
    "key, expected",
    [
        ("build", {"timestamp": "ts", "branch": "main", "commit": "abc"}),
        ("license", "MIT"),
        ("display", {"name": {"en": "Demo"}}),
        ("doc", "a.md"),
    ],
)
def test_tojson_valid_includes_optional_fields(key: str, expected: object) -> None:
    product = Product(
        name="demo",
        doc="a.md",
        license="MIT",
        build=BUILD,
        display=LocDisplayMapper(name=LocMapper(en="Demo")),
    )
    assert compare("eq", product.to_json()[key], expected)


# --- to_toml ---


@pytest.mark.parametrize("fragment", ['name = "demo"', "1.2.3"])
def test_totoml_valid_contains_fragment(fragment: str) -> None:
    assert compare("in", fragment, Product(name="demo", version="1.2.3").to_toml())


# --- export ---


@pytest.mark.parametrize("mode", ["xml", "toml"])
def test_export_valid_selects_text_writer(mock_add_writer: MockType, mode: str) -> None:
    Product(name="demo").export(mode, "out")  # type: ignore[arg-type]
    mock_add_writer.assert_called_once_with("text")


def test_export_valid_writes_xml_content(mock_add_writer: MockType) -> None:
    product = Product(name="demo")
    product.export("xml", "out.xml")
    mock_add_writer.return_value.write.assert_called_once_with(product.to_xml(), "out.xml")


def test_export_valid_writes_toml_content(mock_add_writer: MockType) -> None:
    product = Product(name="demo")
    product.export("toml", "out.toml")
    mock_add_writer.return_value.write.assert_called_once_with(product.to_toml(), "out.toml")


def test_export_invalid_unsupported_mode(mock_add_writer: MockType) -> None:
    with pytest.raises(AttributeError):
        Product(name="demo").export("yaml", "out")  # type: ignore[arg-type]
