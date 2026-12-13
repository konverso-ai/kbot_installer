"""Tests for service.checksum module."""

import pytest
from service.checksum import Checksum
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        pytest.param(None, Checksum(), id="none"),
        pytest.param({}, Checksum(), id="empty"),
        pytest.param({"md5": "a", "sha1": "b"}, Checksum(md5="a", sha1="b"), id="partial"),
        pytest.param(
            {"md5": "a", "sha1": "b", "sha256": "c", "sha512": "d"},
            Checksum(md5="a", sha1="b", sha256="c", sha512="d"),
            id="full",
        ),
    ],
)
def test_fromjson_valid_builds_checksum(data, expected) -> None:
    """It builds a Checksum from a payload, empty when falsy."""
    assert compare("eq", Checksum.from_json(data), expected)
