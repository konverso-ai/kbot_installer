"""Integration tests for installer_support.kbot_commands.validate_license: runs a real bin/python.sh."""

from collections.abc import Callable
from pathlib import Path

import pytest

from installer_support.kbot_commands import validate_license
from utils.utils_for_unit_tests import compare


def test_validatelicense_valid_returns_nothing_for_a_valid_license(
    tmp_path: Path, make_python_sh: Callable[[str, int], None]
) -> None:
    make_python_sh("Valid LICENSE", 0)

    assert compare("is", validate_license(tmp_path), None)


def test_validatelicense_invalid_raises_with_checker_reason(
    tmp_path: Path, make_python_sh: Callable[[str, int], None]
) -> None:
    make_python_sh("ERROR : LICENSE is expired.", 1)

    with pytest.raises(RuntimeError, match=r"var/license\.key.*LICENSE is expired"):
        validate_license(tmp_path)
