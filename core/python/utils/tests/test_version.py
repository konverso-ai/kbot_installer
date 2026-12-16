"""Tests for utils.version module."""

import pytest

from utils.utils_for_unit_tests import compare
from utils.version import Version


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("2024.02.0042", (2024, 2, 42)),
        ("1.2.3", (1, 2, 3)),
        ("2024.02-dev", (2024, 2, 0)),
        ("10.0", (10, 0, 0)),
    ],
)
def test_version_valid_parses_components(version: str, expected: tuple[int, int, int]) -> None:
    parsed = Version(version)

    assert compare("eq", (parsed.major, parsed.minor, parsed.patch), expected)


@pytest.mark.parametrize("version", ["foo", "not-a-version"])
def test_version_invalid_rejects_malformed_string(version: str) -> None:
    with pytest.raises(ValueError, match="Invalid version"):
        Version(version)


def test_version_invalid_rejects_unexpected_parse_result(mocker) -> None:
    mocker.patch("utils.version.parse", autospec=True, return_value="not-a-packaging-version")

    with pytest.raises(TypeError, match="Invalid version"):
        Version("1.2.3")


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("2024.02.0042", "2024.2.0042"),
        ("1.2.3", "1.2.0003"),
        ("10.0.1", "10.0.0001"),
        ("", ""),
    ],
)
def test_tostr_valid_formats_patch(version: str, expected: str) -> None:
    assert compare("eq", Version(version).to_str(), expected)


def test_tostr_valid_without_patch() -> None:
    assert compare("eq", Version("1.2.3").to_str(with_patch=False), "1.2")


@pytest.mark.parametrize(("env", "expected"), [("dev", "1.2.0003-dev"), ("", "1.2.0003")])
def test_tostr_valid_with_env_appends_dev_suffix_only_for_dev(env: str, expected: str) -> None:
    assert compare("eq", Version("1.2.3", env=env).to_str(with_env=True), expected)


@pytest.mark.parametrize(
    ("version", "expected"),
    [("2025.03", "2025.03"), ("1.0.0", "1.0.0"), ("", "")],
)
def test_tojsonstr_valid_preserves_source_format(version: str, expected: str) -> None:
    assert compare("eq", Version(version).to_json_str(), expected)


def test_tojsonstr_valid_without_source_falls_back_to_to_str() -> None:
    bumped = Version("1.2.3").bump_patch()

    assert compare("eq", bumped.to_json_str(), "1.2.0004")


@pytest.mark.parametrize(
    ("version", "method", "expected"),
    [
        ("1.2.3", "bump_patch", (1, 2, 4)),
        ("1.2.9999", "bump_patch", (1, 2, 10000)),
        ("1.2.3", "bump_minor", (1, 3, 0)),
        ("1.2.3", "bump_major", (2, 0, 0)),
    ],
)
def test_bump_valid_increments_component(version: str, method: str, expected: tuple[int, int, int]) -> None:
    bumped = getattr(Version(version), method)()

    assert compare("eq", (bumped.major, bumped.minor, bumped.patch), expected)


def test_bump_valid_keeps_env() -> None:
    assert compare("eq", Version("1.2.3", env="").bump_minor().env, "")


def test_empty_valid_is_falsy() -> None:
    assert compare("not", Version.empty())


def test_empty_valid_serializes_to_empty_string() -> None:
    assert compare("eq", Version.empty().to_str(), "")


def test_parse_valid_returns_same_instance_for_version() -> None:
    version = Version("1.2.3")

    assert compare("is", Version.parse(version), version)


@pytest.mark.parametrize("value", [None, ""])
def test_parse_valid_empty_values_give_empty_version(value: str | None) -> None:
    assert compare("eq", Version.parse(value), Version.empty())


def test_parse_valid_builds_from_string() -> None:
    assert compare("eq", Version.parse("1.2.3"), Version("1.2.3"))


def test_parse_invalid_rejects_unsupported_type() -> None:
    with pytest.raises(TypeError, match="Expected version string or Version"):
        Version.parse(123)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("left", "operator", "right", "expected"),
    [
        ("1.2.3", "lt", "1.2.4", True),
        ("1.2.3", "gt", "1.2.4", False),
        ("1.2.3", "eq", "1.2.0003", True),
        ("1.3.0", "gt", "1.2.9999", True),
        ("2.0.0", "ge", "1.9.9999", True),
        ("1.0.0", "le", "1.0.0", True),
        ("", "lt", "0.0.0", True),
    ],
)
def test_version_valid_orders_versions(left: str, operator: str, right: str, expected: bool) -> None:
    assert compare("eq", compare(operator, Version(left), Version(right)), expected)


def test_eq_invalid_other_type_returns_notimplemented() -> None:
    assert compare("is", Version("1.2.3").__eq__("1.2.3"), NotImplemented)


def test_lt_invalid_other_type_returns_notimplemented() -> None:
    assert compare("is", Version("1.2.3").__lt__("1.2.4"), NotImplemented)


@pytest.mark.parametrize(
    ("version", "expected"),
    [("1.2.3", "Version(major=1, minor=2, patch=3)"), ("", "Version(empty)")],
)
def test_repr_valid_describes_version(version: str, expected: str) -> None:
    assert compare("eq", repr(Version(version)), expected)


def test_str_valid_uses_to_str() -> None:
    assert compare("eq", str(Version("1.2.3")), "1.2.0003")


def test_hash_valid_is_consistent_with_equality() -> None:
    assert compare("eq", hash(Version("1.2.3")), hash(Version("1.2.0003")))


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({}, "release-1.2"),
        ({"with_patch": True, "with_env": True}, "release-1.2.0003-dev"),
    ],
)
def test_tobranch_valid_formats_branch_name(kwargs: dict[str, bool], expected: str) -> None:
    assert compare("eq", Version("1.2.3", env="dev").to_branch(**kwargs), expected)
