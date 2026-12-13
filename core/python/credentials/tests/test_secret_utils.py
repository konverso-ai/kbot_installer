"""Tests for credentials.secret_utils module."""

import pytest
from pydantic import SecretStr

from credentials.secret_utils import secret_value
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    ("secret", "expected"),
    [
        pytest.param(None, None, id="none"),
        pytest.param(SecretStr("s3cret"), "s3cret", id="secret"),
        pytest.param("plain", None, id="other-type"),
    ],
)
def test_secretvalue_valid_unwraps_secret(secret: object, expected: str | None) -> None:
    """Test secret_value unwraps a SecretStr and maps None to None."""
    assert compare("eq", secret_value(secret), expected)
