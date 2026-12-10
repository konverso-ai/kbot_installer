"""Tests for the auth package namespace."""

import auth
from utils.utils_for_unit_tests import compare


def test_init_valid_exports_public_names() -> None:
    assert compare(
        "eq",
        sorted(auth.__all__),
        ["HttpAuthBase", "add_auth", "add_http_auth", "add_ssh_auth"],
    )


def test_init_valid_add_auth_is_factory_function() -> None:
    from auth.factory import add_auth

    assert compare("is", auth.add_auth, add_auth)
