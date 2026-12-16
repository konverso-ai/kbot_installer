"""Tests for auth.http.factory module."""

from auth.http.factory import add_http_auth
from utils.utils_for_unit_tests import compare


def test_addhttpauth_valid_builds_module_name(
    mock_build_module_name, mock_build_class_name, mock_factory_function
) -> None:
    _ = add_http_auth("basic")
    mock_build_module_name.assert_called_once_with("basic", "auth")


def test_addhttpauth_valid_builds_class_name(
    mock_build_module_name, mock_build_class_name, mock_factory_function
) -> None:
    _ = add_http_auth("basic")
    mock_build_class_name.assert_called_once_with("basic", "auth")


def test_addhttpauth_valid_loads_class_from_http_package(
    mock_build_module_name, mock_build_class_name, mock_factory_function
) -> None:
    _ = add_http_auth("basic")
    mock_factory_function.assert_called_once_with("auth.http.basic_auth", "BasicAuth")


def test_addhttpauth_valid_passes_kwargs_to_class(
    mock_build_module_name, mock_build_class_name, mock_factory_function
) -> None:
    _ = add_http_auth("basic", username="u")
    mock_factory_function.return_value.assert_called_once_with(username="u")


def test_addhttpauth_valid_returns_instance(
    mock_build_module_name, mock_build_class_name, mock_factory_function
) -> None:
    result = add_http_auth("basic")
    assert compare("is", result, mock_factory_function.return_value.return_value)
