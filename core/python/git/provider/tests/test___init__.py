"""Tests for the git.provider package ``__init__``."""

import pytest

from utils.utils_for_unit_tests import compare

import git.provider as package
from git.provider.base import ProviderBase
from git.provider.config import DEFAULT_PROVIDERS_CONFIG
from git.provider.factory import add_provider


def test_package_valid_all_lists_public_names() -> None:
    """The package exports exactly its public API."""
    assert compare("eq", sorted(package.__all__), ["DEFAULT_PROVIDERS_CONFIG", "ProviderBase", "add_provider"])


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("ProviderBase", ProviderBase),
        ("DEFAULT_PROVIDERS_CONFIG", DEFAULT_PROVIDERS_CONFIG),
        ("add_provider", add_provider),
    ],
)
def test_package_valid_reexports_object(name: str, expected: object) -> None:
    """Each exported name is the object defined in its submodule."""
    assert compare("is", getattr(package, name), expected)
