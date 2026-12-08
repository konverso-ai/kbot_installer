"""Regression tests for the bin/install.sh wrapper.

The wrapper must not source kbot env.sh (chicken-and-egg: kbot is downloaded by the installer)
nor set PYTHONPATH (kbot's path would leak into the isolated installer interpreter).
"""

import pytest

from utils.utils_for_unit_tests import compare


def test_installsh_valid_wrapper_exists(install_sh_path) -> None:
    assert compare("eq", install_sh_path.is_file(), True)


@pytest.mark.parametrize("forbidden", ["env.sh", "source", "PYTHONPATH"])
def test_installsh_valid_code_avoids(install_sh_code, forbidden) -> None:
    assert compare("not_in", forbidden, install_sh_code)
