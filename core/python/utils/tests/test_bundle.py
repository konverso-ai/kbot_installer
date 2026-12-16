"""Tests for utils.bundle module."""

import json
from pathlib import Path

import pytest
from utils.bundle import Bundle
from utils.product.product import Product
from utils.utils_for_unit_tests import compare
from utils.version import Version

MINIMAL = {"name": "demo", "version": "1.2.3", "versions": []}


@pytest.mark.parametrize(
    ("field", "expected"),
    [
        ("name", "demo"),
        ("version", Version("1.2.3")),
        ("created_by", ""),
        ("created_on", ""),
        ("created_from", ""),
        ("timestamp", ""),
        ("versions", []),
    ],
)
def test_bundle_valid_minimal_uses_defaults(field, expected) -> None:
    assert compare("eq", getattr(Bundle(**MINIMAL), field), expected)


def test_bundle_valid_keeps_version_instance() -> None:
    version = Version("1.2.3")

    assert compare("eq", Bundle(name="demo", version=version, versions=[]).version, version)


def test_bundle_valid_holds_products() -> None:
    product = Product(name="p1", version="1.0.0")

    assert compare("eq", Bundle(name="demo", version="1.0.0", versions=[product]).versions, [product])


def test_bundle_valid_dump_serializes_version_with_to_str() -> None:
    assert compare("eq", Bundle(**MINIMAL).model_dump()["version"], Version("1.2.3").to_str())


@pytest.mark.parametrize("version", ["", None])
def test_bundle_invalid_rejects_empty_version(version) -> None:
    with pytest.raises(ValueError, match="Bundle version is required"):
        Bundle(name="demo", version=version, versions=[])


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        pytest.param(None, Path("demo.json"), id="without-version"),
        pytest.param(Version("1.2.3"), Path(f"demo-{Version('1.2.3')}.json"), id="with-version"),
    ],
)
def test_filename_valid_builds_path(version, expected) -> None:
    assert compare("eq", Bundle.file_name("demo", version), expected)


def test_fromname_valid_parses_name() -> None:
    assert compare("eq", Bundle.from_name("my-demo-1.2.3").name, "my-demo")


def test_fromname_valid_parses_version() -> None:
    assert compare("eq", Bundle.from_name("demo-1.2.3").version, Version("1.2.3"))


def test_fromname_valid_has_no_products() -> None:
    assert compare("eq", Bundle.from_name("demo-1.2.3").versions, [])


def test_fromname_invalid_without_separator_raises() -> None:
    with pytest.raises(ValueError):
        Bundle.from_name("demo")


@pytest.mark.parametrize(
    "content",
    [json.dumps(MINIMAL), MINIMAL],
    ids=["json-string", "parsed-dict"],
)
def test_fromjson_valid_accepts_string_and_dict(content) -> None:
    assert compare("eq", Bundle.from_json(content).name, "demo")


def test_fromjson_valid_parses_nested_products() -> None:
    payload = {**MINIMAL, "versions": [{"name": "p1", "version": "1.0.0"}]}

    assert compare("eq", [type(p) for p in Bundle.from_json(payload).versions], [Product])


def test_fromjson_invalid_raises_on_bad_json() -> None:
    with pytest.raises(json.JSONDecodeError):
        Bundle.from_json("not-json")


def test_tojson_valid_returns_expected_shape() -> None:
    bundle = Bundle(
        name="demo",
        version="1.2.3",
        created_by="alice",
        created_on="2024-01-01",
        created_from="ci",
        timestamp="2024-01-01T00:00:00",
        versions=[],
    )

    assert compare(
        "eq",
        bundle.to_json(),
        {
            "name": "demo",
            "version": bundle.version.to_json_str(),
            "created_by": "alice",
            "created_on": "2024-01-01",
            "created_from": "ci",
            "timestamp": "2024-01-01T00:00:00",
            "versions": [],
        },
    )


def test_tojson_valid_serializes_nested_products() -> None:
    product = Product(name="p1", version="1.0.0")
    bundle = Bundle(name="demo", version="1.2.3", versions=[product])

    assert compare("eq", bundle.to_json()["versions"], [product.to_json()])


def test_tojson_valid_round_trips_through_fromjson() -> None:
    bundle = Bundle(name="demo", version="1.2.3", versions=[Product(name="p1", version="1.0.0")])

    assert compare("eq", Bundle.from_json(bundle.to_json()).to_json(), bundle.to_json())


def test_export_valid_uses_text_writer(mock_bundle_writer) -> None:
    Bundle(**MINIMAL).export("json", "custom.json")

    mock_bundle_writer.assert_called_once_with("text")


def test_export_valid_writes_json_at_given_path(mock_bundle_writer) -> None:
    bundle = Bundle(**MINIMAL)

    bundle.export("json", "custom.json")

    mock_bundle_writer.return_value.write.assert_called_once_with(
        json.dumps(bundle.to_json(), indent=4), "custom.json"
    )


def test_export_valid_defaults_to_bundle_file_name(mock_bundle_writer) -> None:
    bundle = Bundle(**MINIMAL)

    bundle.export("json")

    mock_bundle_writer.return_value.write.assert_called_once_with(
        json.dumps(bundle.to_json(), indent=4), Bundle.file_name("demo", Version("1.2.3"))
    )


def test_export_invalid_rejects_unsupported_mode(mock_bundle_writer) -> None:
    with pytest.raises(AttributeError):
        Bundle(**MINIMAL).export("yaml", "bundle.yaml")  # type: ignore[arg-type]
