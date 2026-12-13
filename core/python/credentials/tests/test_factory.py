"""Tests for credentials.factory module."""

from unittest.mock import NonCallableMock

from credentials.factory import add_credentials
from utils.utils_for_unit_tests import compare


def test_addcredentials_valid_delegates_to_factory_method(mock_factory_method: NonCallableMock) -> None:
    """Test add_credentials delegates to factory_method with name/package."""
    add_credentials("nexus", username="user")

    mock_factory_method.assert_called_once_with("nexus", "credentials", username="user")


def test_addcredentials_valid_returns_factory_method_result(mock_factory_method: NonCallableMock) -> None:
    """Test add_credentials returns what factory_method built."""
    assert compare("eq", add_credentials("nexus"), mock_factory_method.return_value)


def test_addcredentials_valid_auth_type_resolves_module_and_class(mock_factory_function: NonCallableMock) -> None:
    """Test auth_type folds into the module and class names."""
    add_credentials("github", "ssh")

    mock_factory_function.assert_called_once_with(
        "credentials.github.ssh_github_credentials", "SshGithubCredentials"
    )


def test_addcredentials_valid_auth_type_passes_kwargs(mock_factory_function: NonCallableMock) -> None:
    """Test kwargs reach the credentials class constructor."""
    add_credentials("github", "ssh", username="u")

    mock_factory_function.return_value.assert_called_once_with(username="u")


def test_addcredentials_valid_auth_type_returns_instance(mock_factory_function: NonCallableMock) -> None:
    """Test the instance built by the class is returned."""
    assert compare("eq", add_credentials("github", "ssh"), "instance")
