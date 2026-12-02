"""Shared fixtures for the ``auth`` package-level tests."""

import httpx
import pytest
from pydantic import SecretStr

from auth.login_refresh_auth import LoginRefreshAuth


# --- factory ---
@pytest.fixture
def mock_add_ssh_auth(mocker: pytest.MonkeyPatch):
    """Provide a mock of the SSH auth factory used by ``auth.factory``.

    Replaces: auth.factory.add_ssh_auth.
    Kind: mock.
    Behaviour: autospec'd function returning an auto-generated instance.
    Not exercised: real SSH auth construction and class loading.
    Scope: function.
    """
    return mocker.patch("auth.factory.add_ssh_auth", autospec=True)


@pytest.fixture
def mock_add_http_auth(mocker: pytest.MonkeyPatch):
    """Provide a mock of the HTTP auth factory used by ``auth.factory``.

    Replaces: auth.factory.add_http_auth.
    Kind: mock.
    Behaviour: autospec'd function returning an auto-generated instance.
    Not exercised: real HTTP auth construction and class loading.
    Scope: function.
    """
    return mocker.patch("auth.factory.add_http_auth", autospec=True)


# --- login_refresh_auth ---
@pytest.fixture
def make_login_auth():
    """Provide a factory of ``LoginRefreshAuth`` with preset tokens.

    Replaces: nothing.
    Kind: data.
    Behaviour: returns an auth whose access secret and refresh token are set.
    Not exercised: the network login that normally fills the tokens.
    Scope: function.
    """

    def _make(
        secret: str = "old-access",  # noqa: S107
        refresh_token: str | None = "old-refresh",  # noqa: S107
    ) -> LoginRefreshAuth:
        auth = LoginRefreshAuth(username="user", password=SecretStr("pass"))
        auth.secret = SecretStr(secret)
        auth._refresh_token = refresh_token
        return auth

    return _make


@pytest.fixture
def mock_http_client(mocker: pytest.MonkeyPatch):
    """Provide a strict mock of ``httpx.AsyncClient`` instance.

    Replaces: nothing (passed as argument to the unit under test).
    Kind: mock.
    Behaviour: ``post`` is an awaitable returning a ``200`` JSON response by default.
    Not exercised: real HTTP transport.
    Scope: function.
    """
    client = mocker.create_autospec(httpx.AsyncClient, instance=True, spec_set=True)
    client.post.return_value = httpx.Response(
        200,
        json={"access_token": "new-access", "refresh_token": "new-refresh"},
        request=httpx.Request("POST", "https://auth.example.com/refresh"),
    )
    return client


@pytest.fixture
def mock_async_client_class(mocker: pytest.MonkeyPatch, mock_http_client):
    """Provide a mock of the ``httpx.AsyncClient`` class used by the login.

    Replaces: auth.login_refresh_auth.httpx.AsyncClient.
    Kind: mock.
    Behaviour: instances act as their own async context manager and answer
        ``post`` with a ``200`` response holding access and refresh tokens.
    Not exercised: real HTTP transport.
    Scope: function.
    """
    cls = mocker.patch("auth.login_refresh_auth.httpx.AsyncClient", autospec=True)
    mock_http_client.post.return_value = httpx.Response(
        200,
        json={"access_token": "access-token", "refresh_token": "refresh-token"},
        request=httpx.Request("POST", "https://auth.example.com/login"),
    )
    cls.return_value.__aenter__.return_value = mock_http_client
    return cls
