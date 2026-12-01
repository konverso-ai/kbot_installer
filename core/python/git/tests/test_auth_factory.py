"""Tests for URL-driven git authentication selection."""

from pathlib import Path

import pytest
from pytest_mock import MockerFixture

from git.auth_factory import add_auth_for_scheme, add_auth_for_url
from git.remote_url import RemoteScheme
from utils.utils_for_unit_tests import compare

_MODULE = "git.auth_factory"


def test_addauthforurl_valid_detects_scheme_from_url(mocker: MockerFixture) -> None:
    detect = mocker.patch(f"{_MODULE}.detect_remote_scheme", autospec=True)
    detect.return_value = RemoteScheme.LOCAL

    add_auth_for_url("/some/path")

    detect.assert_called_once_with("/some/path")


def test_addauthforurl_valid_ssh_ignores_http_credentials(
    mock_add_ssh_auth, mock_add_http_auth
) -> None:
    add_auth_for_url(
        "git@github.com:org/repo.git",
        username="john",
        password="secret",
        use_agent=False,
    )

    mock_add_http_auth.assert_not_called()


def test_addauthforscheme_valid_https_builds_basic_auth(mock_add_http_auth) -> None:
    add_auth_for_scheme(RemoteScheme.HTTP, username="john", password="secret")

    mock_add_http_auth.assert_called_once_with("basic", username="john", password="secret")


def test_addauthforscheme_valid_https_returns_builder_result(mock_add_http_auth) -> None:
    result = add_auth_for_scheme(RemoteScheme.HTTP, username="john", password="secret")

    assert compare("is", result, mock_add_http_auth.return_value)


@pytest.mark.parametrize("scheme", [RemoteScheme.LOCAL, RemoteScheme.ANONYMOUS])
def test_addauthforscheme_valid_no_auth_transport_returns_none(scheme: RemoteScheme) -> None:
    assert compare("is", add_auth_for_scheme(scheme), None)


@pytest.mark.parametrize(
    ("username", "password"),
    [(None, None), ("john", None), (None, "secret"), ("", "secret")],
)
def test_addauthforscheme_invalid_https_missing_credentials(
    username: str | None, password: str | None
) -> None:
    with pytest.raises(ValueError, match="requires both a username and a password"):
        add_auth_for_scheme(RemoteScheme.HTTP, username=username, password=password)


def test_addauthforscheme_valid_ssh_returns_builder_result(
    mock_add_ssh_auth,
) -> None:
    result = add_auth_for_scheme(RemoteScheme.SSH, use_agent=True)

    assert compare("is", result, mock_add_ssh_auth.return_value)


def test_addauthforscheme_valid_ssh_forwards_explicit_options(mock_add_ssh_auth) -> None:
    add_auth_for_scheme(RemoteScheme.SSH, private_key="KEY")

    mock_add_ssh_auth.assert_called_once_with("ssh", private_key="KEY")


def test_addauthforscheme_valid_ssh_agent_when_no_key_on_disk(
    mock_add_ssh_auth, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SSH_AUTH_SOCK", "/tmp/agent.sock")  # noqa: S108

    add_auth_for_scheme(RemoteScheme.SSH, ssh_directory=tmp_path)

    mock_add_ssh_auth.assert_called_once_with("ssh", ssh_directory=tmp_path, use_agent=True)


def test_addauthforscheme_valid_ssh_agent_with_default_directory(
    mock_add_ssh_auth, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SSH_AUTH_SOCK", "/tmp/agent.sock")  # noqa: S108
    monkeypatch.setattr(f"{_MODULE}._DEFAULT_SSH_DIRECTORY", tmp_path)

    add_auth_for_scheme(RemoteScheme.SSH)

    mock_add_ssh_auth.assert_called_once_with("ssh", use_agent=True)


def test_addauthforscheme_valid_ssh_keeps_key_lookup_when_key_exists(
    mock_add_ssh_auth, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SSH_AUTH_SOCK", "/tmp/agent.sock")  # noqa: S108
    (tmp_path / "id_ed25519").write_text("PRIVATE KEY")

    add_auth_for_scheme(RemoteScheme.SSH, ssh_directory=tmp_path)

    mock_add_ssh_auth.assert_called_once_with("ssh", ssh_directory=tmp_path)


def test_addauthforscheme_valid_ssh_keeps_key_lookup_without_agent(
    mock_add_ssh_auth, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("SSH_AUTH_SOCK", raising=False)

    add_auth_for_scheme(RemoteScheme.SSH, ssh_directory=tmp_path)

    mock_add_ssh_auth.assert_called_once_with("ssh", ssh_directory=tmp_path)


def test_addauthforscheme_valid_ssh_explicit_use_agent_wins(
    mock_add_ssh_auth, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SSH_AUTH_SOCK", "/tmp/agent.sock")  # noqa: S108

    add_auth_for_scheme(RemoteScheme.SSH, use_agent=False, ssh_directory=tmp_path)

    mock_add_ssh_auth.assert_called_once_with("ssh", use_agent=False, ssh_directory=tmp_path)
