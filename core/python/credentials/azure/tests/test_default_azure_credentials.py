"""Tests for credentials.azure.default_azure_credentials module."""

from pytest_mock import MockerFixture

from credentials.azure.default_azure_credentials import default_azure_credentials
from utils.utils_for_unit_tests import compare


def test_defaultazurecredentials_valid_builds_default_credential(mocker: MockerFixture) -> None:
    """Test DefaultAzureCredential is built without argument, ignoring kwargs."""
    mock = mocker.patch("credentials.azure.default_azure_credentials.DefaultAzureCredential", autospec=True)

    default_azure_credentials(ignored=1)

    mock.assert_called_once_with()


def test_defaultazurecredentials_valid_returns_credential(mocker: MockerFixture) -> None:
    """Test the built credential is returned."""
    mock = mocker.patch("credentials.azure.default_azure_credentials.DefaultAzureCredential", autospec=True)

    assert compare("is", default_azure_credentials(), mock.return_value)
