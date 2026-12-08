"""Tests for credentials.azure.client_secret_credentials module."""

import pytest
from pytest_mock import MockerFixture

from credentials.azure.client_secret_credentials import client_secret_credentials
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    "args",
    [
        pytest.param((None, "c", "s"), id="no-tenant"),
        pytest.param(("t", "", "s"), id="no-client"),
        pytest.param(("t", "c", None), id="no-secret"),
    ],
)
def test_clientsecretcredentials_invalid_missing_value(args: tuple[str | None, ...]) -> None:
    """Test a missing tenant, client or secret raises ValueError."""
    with pytest.raises(ValueError, match="required"):
        client_secret_credentials(*args)


def test_clientsecretcredentials_valid_builds_credential(mocker: MockerFixture) -> None:
    """Test the Azure credential is built from the three values."""
    mock = mocker.patch("credentials.azure.client_secret_credentials.ClientSecretCredential", autospec=True)

    client_secret_credentials("t", "c", "s")

    mock.assert_called_once_with("t", "c", "s")


def test_clientsecretcredentials_valid_returns_credential(mocker: MockerFixture) -> None:
    """Test the built credential is returned."""
    mock = mocker.patch("credentials.azure.client_secret_credentials.ClientSecretCredential", autospec=True)

    assert compare("is", client_secret_credentials("t", "c", "s"), mock.return_value)
