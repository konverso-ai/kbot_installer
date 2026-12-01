"""Tests for DownloadableBase."""

from __future__ import annotations

from pathlib import Path

import pytest

from downloadable.base import DownloadableBase
from utils.utils_for_unit_tests import compare


class _Concrete(DownloadableBase):
    def download(self, path: Path | str) -> None:
        super().download(path)


def test_downloadablebase_invalid_abstract_cannot_be_instantiated() -> None:
    """The interface is abstract and cannot be instantiated directly."""
    with pytest.raises(TypeError):
        DownloadableBase()  # type: ignore[abstract]


def test_downloadablebase_valid_concrete_subclass_downloads_nothing() -> None:
    """A concrete subclass reaching the abstract body returns None."""
    assert compare("is", _Concrete().download(Path("target")), None)
