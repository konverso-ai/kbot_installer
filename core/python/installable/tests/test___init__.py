"""Tests for the installable package exports."""

import installable
from installable.base import InstallableBase
from installable.factory import create_installable
from utils.utils_for_unit_tests import compare


def test_init_valid_exports_names() -> None:
    assert compare("eq", sorted(installable.__all__), ["InstallableBase", "create_installable"])


def test_init_valid_reexports_same_objects() -> None:
    assert compare(
        "eq",
        (installable.InstallableBase, installable.create_installable),
        (InstallableBase, create_installable),
    )
