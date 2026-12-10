"""Tests for the auth.factory module's add_auth dispatcher."""

from auth.factory import add_auth
from utils.utils_for_unit_tests import compare


def test_addauth_valid_ssh_calls_add_ssh_auth(mock_add_ssh_auth, mock_add_http_auth) -> None:
    _ = add_auth("ssh", username="git")
    mock_add_ssh_auth.assert_called_once_with("ssh", username="git")


def test_addauth_valid_ssh_skips_add_http_auth(mock_add_ssh_auth, mock_add_http_auth) -> None:
    _ = add_auth("ssh", username="git")
    mock_add_http_auth.assert_not_called()


def test_addauth_valid_ssh_returns_factory_result(mock_add_ssh_auth, mock_add_http_auth) -> None:
    result = add_auth("ssh")
    assert compare("is", result, mock_add_ssh_auth.return_value)


def test_addauth_valid_other_transport_calls_add_http_auth(
    mock_add_ssh_auth, mock_add_http_auth
) -> None:
    _ = add_auth("basic", username="user", password="pass")  # noqa: S106
    mock_add_http_auth.assert_called_once_with("basic", username="user", password="pass")  # noqa: S106


def test_addauth_valid_other_transport_skips_add_ssh_auth(
    mock_add_ssh_auth, mock_add_http_auth
) -> None:
    _ = add_auth("basic")
    mock_add_ssh_auth.assert_not_called()


def test_addauth_valid_other_transport_returns_factory_result(
    mock_add_ssh_auth, mock_add_http_auth
) -> None:
    result = add_auth("basic")
    assert compare("is", result, mock_add_http_auth.return_value)
