"""Tests for auth.login_refresh_auth module."""

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from auth.login_refresh_auth import LoginRefreshAuth
from utils.utils_for_unit_tests import compare

BASE_URL = "https://auth.example.com"


@pytest.mark.asyncio
async def test_login_valid_stores_access_token(mock_async_client_class) -> None:
    auth = LoginRefreshAuth(username="user", password=SecretStr("pass"))
    await auth._login(BASE_URL)
    assert compare("eq", auth.secret.get_secret_value(), "access-token")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "token, expected",
    [
        pytest.param({"access_token": "a", "refresh_token": "r"}, "r", id="with-refresh"),
        pytest.param({"access_token": "a"}, None, id="access-only"),
    ],
)
async def test_login_valid_stores_refresh_token(
    mock_async_client_class, mock_http_client, token: dict, expected: str | None
) -> None:
    mock_http_client.post.return_value = httpx.Response(
        200, json=token, request=httpx.Request("POST", BASE_URL)
    )
    auth = LoginRefreshAuth(username="user", password=SecretStr("pass"))
    await auth._login(BASE_URL)
    assert compare("eq", auth._refresh_token, expected)


@pytest.mark.asyncio
async def test_login_valid_posts_credentials(mock_async_client_class, mock_http_client) -> None:
    auth = LoginRefreshAuth(username="user", password=SecretStr("pass"))
    await auth._login(BASE_URL)
    mock_http_client.post.assert_awaited_once_with(
        "login", data={"username": "user", "password": "pass"}
    )


@pytest.mark.asyncio
async def test_login_valid_builds_client_with_base_url(mock_async_client_class) -> None:
    auth = LoginRefreshAuth(username="user", password=SecretStr("pass"))
    await auth._login(BASE_URL)
    mock_async_client_class.assert_called_once_with(
        base_url=BASE_URL, timeout=30, follow_redirects=True
    )


@pytest.mark.asyncio
async def test_login_invalid_http_error_propagates(
    mock_async_client_class, mock_http_client
) -> None:
    mock_http_client.post.return_value = httpx.Response(
        401, request=httpx.Request("POST", BASE_URL)
    )
    auth = LoginRefreshAuth(username="user", password=SecretStr("pass"))
    with pytest.raises(httpx.HTTPStatusError):
        await auth._login(BASE_URL)


@pytest.mark.asyncio
async def test_refresh_valid_updates_access_token(make_login_auth, mock_http_client) -> None:
    auth = make_login_auth()
    await auth._refresh(mock_http_client)
    assert compare("eq", auth.secret.get_secret_value(), "new-access")


@pytest.mark.asyncio
async def test_refresh_valid_updates_refresh_token(make_login_auth, mock_http_client) -> None:
    auth = make_login_auth()
    await auth._refresh(mock_http_client)
    assert compare("eq", auth._refresh_token, "new-refresh")


@pytest.mark.asyncio
async def test_refresh_valid_posts_refresh_token(make_login_auth, mock_http_client) -> None:
    auth = make_login_auth(refresh_token="old-refresh")  # noqa: S106
    await auth._refresh(mock_http_client)
    mock_http_client.post.assert_awaited_once_with(
        "refresh", json={"refresh_token": "old-refresh"}
    )


@pytest.mark.asyncio
async def test_refresh_valid_skips_without_refresh_token(
    make_login_auth, mock_http_client
) -> None:
    auth = make_login_auth(refresh_token=None)
    await auth._refresh(mock_http_client)
    mock_http_client.post.assert_not_awaited()


@pytest.mark.asyncio
async def test_refresh_valid_keeps_secret_without_refresh_token(
    make_login_auth, mock_http_client
) -> None:
    auth = make_login_auth(secret="unchanged", refresh_token=None)  # noqa: S106
    await auth._refresh(mock_http_client)
    assert compare("eq", auth.secret.get_secret_value(), "unchanged")


@pytest.mark.asyncio
async def test_refresh_valid_ignores_http_error_keeps_secret(
    make_login_auth, mock_http_client
) -> None:
    mock_http_client.post.return_value = httpx.Response(
        401, request=httpx.Request("POST", BASE_URL)
    )
    auth = make_login_auth()
    await auth._refresh(mock_http_client)
    assert compare("eq", auth.secret.get_secret_value(), "old-access")


@pytest.mark.asyncio
async def test_refresh_valid_ignores_http_error_keeps_refresh_token(
    make_login_auth, mock_http_client
) -> None:
    mock_http_client.post.return_value = httpx.Response(
        401, request=httpx.Request("POST", BASE_URL)
    )
    auth = make_login_auth()
    await auth._refresh(mock_http_client)
    assert compare("eq", auth._refresh_token, "old-refresh")


@pytest.mark.parametrize(
    "params, expected",
    [
        pytest.param({"username": "", "password": SecretStr("pass")}, ValidationError, id="empty-username"),
        pytest.param({"username": "user"}, ValidationError, id="missing-password"),
        pytest.param({"username": "user", "password": SecretStr("")}, ValidationError, id="empty-password"),
    ],
)
def test_loginrefreshauth_invalid_rejects_bad_input(
    params: dict, expected: type[BaseException]
) -> None:
    with pytest.raises(expected):
        _ = LoginRefreshAuth(**params)
