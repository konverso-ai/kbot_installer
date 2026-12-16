"""Tests for the updatable package exports."""

import updatable
from updatable.base import UpdatableBase
from updatable.factory import UpdatableName, add_updatable
from updatable.workarea_updatable import WorkareaUpdatable
from utils.utils_for_unit_tests import compare


def test_init_valid_exports_names() -> None:
    assert compare("eq", sorted(updatable.__all__), ["UpdatableBase", "UpdatableName", "WorkareaUpdatable", "add_updatable"])


def test_init_valid_reexports_same_objects() -> None:
    assert compare(
        "eq",
        (updatable.UpdatableBase, updatable.UpdatableName, updatable.WorkareaUpdatable, updatable.add_updatable),
        (UpdatableBase, UpdatableName, WorkareaUpdatable, add_updatable),
    )
