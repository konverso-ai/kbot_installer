"""Tests for installer_support.installer_service."""

from pathlib import Path
from unittest.mock import MagicMock, create_autospec

from git.versioner.base import VersionerBase
from installer_support.installer_service import _version_label


def test_versionlabel_invalid_unexpected_versioner_error_still_lists_product(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    versioner = create_autospec(VersionerBase, instance=True)
    versioner.describe_head.side_effect = NotImplementedError("reftable")
    product = MagicMock()
    product.version.to_json_str.return_value = "1.2.3"

    assert _version_label(tmp_path, product, versioner).startswith("1.2.3 ")
