"""Tests for installable.base module."""

from pathlib import Path

import pytest
from installable.base import InstallableBase
from utils.utils_for_unit_tests import compare


class _Incomplete(InstallableBase):
    pass


class _Complete(InstallableBase):
    def download(self, path: Path) -> None:
        self.path = path


@pytest.mark.parametrize("cls", [InstallableBase, _Incomplete], ids=["base", "without-download"])
def test_installablebase_invalid_abstract_instantiation(cls: type) -> None:
    with pytest.raises(TypeError):
        cls()


def test_installablebase_valid_subclass_implements_download(tmp_path: Path) -> None:
    installable = _Complete()

    installable.download(tmp_path)

    assert compare("eq", installable.path, tmp_path)
