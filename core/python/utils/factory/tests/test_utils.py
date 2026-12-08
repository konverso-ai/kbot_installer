"""Tests for utils.factory.utils."""

import pytest

from utils.factory.utils import build_class_name, build_module_name, snake_to_pascal
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    ("snake_str", "expected"),
    [
        ("word", "Word"),
        ("nexus_provider", "NexusProvider"),
        ("azure_blob_bucket_storage", "AzureBlobBucketStorage"),
        ("", ""),
        ("_", ""),
        ("word__with___underscores", "WordWithUnderscores"),
        ("_private_method", "PrivateMethod"),
        ("method_", "Method"),
        ("mixed_Case_String", "MixedCaseString"),
    ],
)
def test_snaketopascal_valid_converts_to_pascal_case(snake_str, expected) -> None:
    assert compare("eq", snake_to_pascal(snake_str), expected)


@pytest.mark.parametrize(
    ("name", "package", "expected"),
    [
        ("nexus", "provider", "nexus_provider"),
        ("bearer", "auth.http_auth", "bearer_http_auth"),
        ("test", "a.b.c", "test_c"),
        ("", "provider", "_provider"),
        ("nexus", "", "nexus_"),
        ("test", "my_package", "test_my_package"),
    ],
)
def test_buildmodulename_valid_uses_last_package_segment(name, package, expected) -> None:
    assert compare("eq", build_module_name(name, package), expected)


@pytest.mark.parametrize(
    ("name", "package", "expected"),
    [
        ("nexus", "provider", "NexusProvider"),
        ("bearer", "auth.http_auth", "BearerHttpAuth"),
        ("test", "a.b.c", "TestC"),
        ("", "provider", "Provider"),
        ("nexus", "", "Nexus"),
        ("test", "my_package", "TestMyPackage"),
    ],
)
def test_buildclassname_valid_builds_pascal_case_name(name, package, expected) -> None:
    assert compare("eq", build_class_name(name, package), expected)
