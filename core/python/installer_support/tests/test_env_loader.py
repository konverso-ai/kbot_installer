"""Tests for installer_support.env_loader."""

import pytest

from installer_support.env_loader import format_missing_env_vars_message
from utils.utils_for_unit_tests import compare

_HINT = (
    "Variables must be exported to be visible to uv run "
    "(use 'export VAR=value' in ~/.zprofile or ~/.bash_profile). "
    "Verify with: env | grep NEXUS"
)


@pytest.mark.parametrize(
    "var_names, expected",
    [
        pytest.param(["NEXUS_USER"], f"Missing credentials: NEXUS_USER. {_HINT}", id="single"),
        pytest.param(["A", "B"], f"Missing credentials: A, B. {_HINT}", id="several"),
        pytest.param([], f"Missing credentials: . {_HINT}", id="none"),
    ],
)
def test_formatmissingenvvarsmessage_valid_lists_variables(var_names: list[str], expected: str) -> None:
    assert compare("eq", format_missing_env_vars_message(var_names), expected)
