"""Tests for credentials.azure_credentials module."""

from unittest.mock import NonCallableMock

import pytest
from pytest_mock import MockerFixture

from credentials.azure_credentials import AzureCredentials
from utils.utils_for_unit_tests import compare


@pytest.fixture
def mock_default_credential(mocker: MockerFixture) -> NonCallableMock:
    """Patch ``DefaultAzureCredential`` as used by ``credentials.azure_credentials``.

    Replaces: credentials.azure_credentials.DefaultAzureCredential.
    Kind: mock.
    Behaviour: calling the class returns the mock's ``return_value``.
    Not exercised: the real Azure default credential chain.
    Scope: function (fresh call history per test).
    """
    return mocker.patch("credentials.azure_credentials.DefaultAzureCredential", autospec=True)


def test_missingenvvars_valid_returns_empty() -> None:
    """Test no environment variable is required."""
    assert compare("eq", AzureCredentials().missing_env_vars(), [])


def test_getcredential_valid_returns_default_credential(mock_default_credential: NonCallableMock) -> None:
    """Test get_credential returns the DefaultAzureCredential instance."""
    assert compare("is", AzureCredentials().get_credential(), mock_default_credential.return_value)


def test_getcredential_valid_builds_without_arguments(mock_default_credential: NonCallableMock) -> None:
    """Test DefaultAzureCredential is built with no argument."""
    AzureCredentials().get_credential()

    mock_default_credential.assert_called_once_with()
