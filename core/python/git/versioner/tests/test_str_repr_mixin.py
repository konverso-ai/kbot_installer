"""Tests for versioner.str_repr_mixin module."""

import pytest

from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    "auth, expected",
    [(None, "FakeVersioner(auth=False)"), ("AUTH", "FakeVersioner(auth=True)")],
)
def test_str_valid_reports_auth_status(make_str_repr_versioner, auth: str | None, expected: str) -> None:
    assert compare("eq", str(make_str_repr_versioner(auth)), expected)


@pytest.mark.parametrize(
    "auth, expected",
    [(None, "FakeVersioner(auth=None)"), ("AUTH", "FakeVersioner(auth=AUTH)")],
)
def test_repr_valid_shows_auth_object(make_str_repr_versioner, auth: str | None, expected: str) -> None:
    assert compare("eq", repr(make_str_repr_versioner(auth)), expected)
