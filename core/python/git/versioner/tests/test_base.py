"""Tests for versioner.base module."""

from abc import ABC

import pytest

from git.versioner.base import VersionerBase
from utils.utils_for_unit_tests import compare


def test_versionerbase_valid_is_abstract_base_class() -> None:
    assert compare("eq", issubclass(VersionerBase, ABC), True)


@pytest.mark.parametrize("method", ["_get_auth", "clone", "pull", "push", "status", "head_commit_id"])
def test_versionerbase_valid_declares_abstract_method(method: str) -> None:
    assert compare("in", method, VersionerBase.__abstractmethods__)


def test_versionerbase_invalid_cannot_be_instantiated() -> None:
    with pytest.raises(TypeError):
        VersionerBase()
