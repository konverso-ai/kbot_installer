"""Tests for credentials.azure.azure_client_secret_credentials module."""

import pytest

from credentials.azure.azure_client_secret_credentials import AzureClientSecretCredentials
from utils.utils_for_unit_tests import compare

FULL = {"AZURE_TENANT_ID": "t", "AZURE_CLIENT_ID": "c", "AZURE_CLIENT_SECRET": "s"}


@pytest.mark.parametrize(
    ("missing", "expected"),
    [
        pytest.param("AZURE_TENANT_ID", ["AZURE_TENANT_ID"], id="tenant"),
        pytest.param("AZURE_CLIENT_ID", ["AZURE_CLIENT_ID"], id="client"),
        pytest.param("AZURE_CLIENT_SECRET", ["AZURE_CLIENT_SECRET"], id="secret"),
    ],
)
def test_missingenvvars_valid_lists_unset_variable(missing: str, expected: list[str]) -> None:
    """Test missing_env_vars lists the single unset variable."""
    kwargs = {key: value for key, value in FULL.items() if key != missing}

    assert compare("eq", AzureClientSecretCredentials(**kwargs).missing_env_vars(), expected)


def test_missingenvvars_valid_all_unset() -> None:
    """Test every variable is listed when none is set."""
    assert compare(
        "eq",
        AzureClientSecretCredentials().missing_env_vars(),
        ["AZURE_TENANT_ID", "AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET"],
    )


def test_missingenvvars_valid_all_set() -> None:
    """Test nothing is listed when all variables are set."""
    assert compare("eq", AzureClientSecretCredentials(**FULL).missing_env_vars(), [])


def test_clientsecretkwargs_valid_returns_fields() -> None:
    """Test client_secret_kwargs maps the three fields."""
    assert compare(
        "eq",
        AzureClientSecretCredentials(**FULL).client_secret_kwargs(),
        {"tenant_id": "t", "client_id": "c", "client_secret": "s"},
    )
