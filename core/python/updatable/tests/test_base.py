"""Tests for updatable.base module."""

from unittest.mock import NonCallableMagicMock

import pytest
from typing_extensions import override
from updatable.base import UpdatableBase
from utils.utils_for_unit_tests import compare


class _Dummy(UpdatableBase):
    @override
    def __call__(self) -> None:
        self.workarea.install()


class _Incomplete(UpdatableBase):
    pass


@pytest.mark.parametrize("cls", [UpdatableBase, _Incomplete], ids=["base", "without-call"])
def test_updatablebase_invalid_abstract_instantiation(cls: type) -> None:
    with pytest.raises(TypeError):
        cls(NonCallableMagicMock(spec_set=["install"]))


def test_updatablebase_valid_stores_workarea() -> None:
    workarea = NonCallableMagicMock(spec_set=["install"])

    updatable = _Dummy(workarea)

    assert compare("is", updatable.workarea, workarea)


def test_updatablebase_valid_call_runs_subclass_strategy() -> None:
    workarea = NonCallableMagicMock(spec_set=["install"])

    _Dummy(workarea)()

    workarea.install.assert_called_once_with()
