"""Tests for auth.ssh.factory module."""

import pytest

from auth.ssh.factory import add_ssh_auth
from utils.utils_for_unit_tests import compare


def test_addsshauth_valid_builds_module_name(
    mock_build_module_name, mock_build_class_name, mock_factory_function
) -> None:
    _ = add_ssh_auth("ssh")
    mock_build_module_name.assert_called_once_with("ssh", "auth")


def test_addsshauth_valid_builds_class_name(
    mock_build_module_name, mock_build_class_name, mock_factory_function
) -> None:
    _ = add_ssh_auth("ssh")
    mock_build_class_name.assert_called_once_with("ssh", "auth")


def test_addsshauth_valid_loads_class_from_ssh_package(
    mock_build_module_name, mock_build_class_name, mock_factory_function
) -> None:
    _ = add_ssh_auth("ssh")
    mock_factory_function.assert_called_once_with("auth.ssh.ssh_auth", "SshAuth")


def test_addsshauth_valid_passes_kwargs_to_class(
    mock_build_module_name, mock_build_class_name, mock_factory_function
) -> None:
    _ = add_ssh_auth("ssh", use_agent=True)
    mock_factory_function.return_value.assert_called_once_with(use_agent=True)


def test_addsshauth_valid_returns_instance(
    mock_build_module_name, mock_build_class_name, mock_factory_function
) -> None:
    result = add_ssh_auth("ssh")
    assert compare("is", result, mock_factory_function.return_value.return_value)
