"""Tests for the base module."""

from abc import ABC

import pytest

from git.provider.base import ProviderBase
from utils.utils_for_unit_tests import compare


def test_providerbase_valid_is_abstract_base_class() -> None:
    """ProviderBase derives from ABC."""
    assert compare("eq", issubclass(ProviderBase, ABC), True)


def test_providerbase_valid_declares_abstract_methods() -> None:
    """ProviderBase declares the four provider operations as abstract."""
    assert compare(
        "eq",
        set(ProviderBase.__abstractmethods__),
        {"clone_and_checkout", "remote_exists", "get_name", "get_branch"},
    )


def test_providerbase_invalid_cannot_be_instantiated() -> None:
    """ProviderBase cannot be instantiated directly."""
    with pytest.raises(TypeError):
        ProviderBase()
