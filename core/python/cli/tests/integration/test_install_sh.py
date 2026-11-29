"""Regression tests for the bin/install.sh wrapper.

The wrapper must not source kbot env.sh (chicken-and-egg: kbot is downloaded by the installer)
nor set PYTHONPATH (kbot's path would leak into the isolated installer interpreter).
"""

from pathlib import Path

import pytest

from utils.utils_for_unit_tests import compare

_INSTALL_SH = Path(__file__).resolve().parents[5] / "bin" / "install.sh"


@pytest.fixture
def install_sh_code() -> str:
    """Provide the code lines (no blanks, no comments) of bin/install.sh.

    Replaces: nothing.
    Kind: data.
    Behaviour: the script content without comment lines.
    Not exercised: running the script.
    Scope: function (cheap read).
    """
    lines = _INSTALL_SH.read_text(encoding="utf-8").splitlines()
    return "\n".join(line for line in lines if line.strip() and not line.lstrip().startswith("#"))


def test_installsh_valid_wrapper_exists() -> None:
    assert compare("eq", _INSTALL_SH.is_file(), True)


@pytest.mark.parametrize("forbidden", ["env.sh", "source", "PYTHONPATH"])
def test_installsh_valid_code_avoids(install_sh_code, forbidden) -> None:
    assert compare("not_in", forbidden, install_sh_code)
