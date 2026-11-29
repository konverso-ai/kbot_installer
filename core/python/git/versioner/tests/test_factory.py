"""Tests for versioner factory module."""

import pytest
from pytest_mock import MockerFixture

from git.versioner.author import Author
from git.versioner.errors import NotAGitRepositoryError, RemoteNotFoundError, VersionerError
from git.versioner.factory import (
    add_basic_dulwich_versioner,
    add_dulwich_versioner_for_repository,
    add_dulwich_versioner_for_url,
    add_ssh_dulwich_versioner,
    add_transport_versioner,
    add_versioner,
    add_versioner_for_repository_remote,
)
from utils.utils_for_unit_tests import compare

SSH_URL = "git@github.com:konverso-ai/kbot.git"
GITHUB_URL = "https://github.com/konverso-ai/kbot.git"
OTHER_URL = "https://example.com/kbot.git"
AUTHOR = Author(name="Alice", email="alice@example.com")


@pytest.fixture
def mock_factory_method(mocker: MockerFixture):
    """Mock of ``factory_method`` returning the string ``"VERSIONER"``.

    Replaces: git.versioner.factory.factory_method.
    Kind: mock.
    Behaviour: returns ``"VERSIONER"``.
    Not exercised: dynamic module import of the versioner.
    Scope: function (call history is asserted per test).
    """
    return mocker.patch("git.versioner.factory.factory_method", autospec=True, return_value="VERSIONER")


@pytest.mark.parametrize(
    "name, kwargs",
    [
        ("dulwich", {}),
        ("dulwich", {"auth": None}),
        ("dulwich", {"auth": "a", "timeout": 30}),
        ("", {}),
    ],
)
def test_addversioner_valid_forwards_name_and_kwargs(mock_factory_method, name: str, kwargs: dict) -> None:
    add_versioner(name, **kwargs)
    mock_factory_method.assert_called_once_with(name, "git.versioner", **kwargs)


def test_addversioner_valid_returns_factory_result(mock_factory_method) -> None:
    assert compare("eq", add_versioner("dulwich"), "VERSIONER")


@pytest.mark.parametrize(
    "error",
    [ImportError("x"), AttributeError("x"), TypeError("x"), ValueError("x"), FileNotFoundError("x")],
)
def test_addversioner_invalid_propagates_factory_errors(mock_factory_method, error: Exception) -> None:
    mock_factory_method.side_effect = error
    with pytest.raises(type(error)):
        add_versioner("dulwich")


def test_addbasicdulwichversioner_valid_builds_basic_auth(mocker: MockerFixture, mock_add_versioner) -> None:
    mock_auth = mocker.patch("git.versioner.factory.add_http_auth", autospec=True)
    add_basic_dulwich_versioner("john", "secret")
    mock_auth.assert_called_once_with(name="basic", username="john", password="secret")


@pytest.mark.parametrize(
    "author, expected",
    [
        pytest.param(None, {"name": "dulwich", "auth": "AUTH"}, id="no-author"),
        pytest.param(AUTHOR, {"name": "dulwich", "auth": "AUTH", "author": AUTHOR}, id="author"),
    ],
)
def test_addbasicdulwichversioner_valid_forwards_auth_and_author(
    mocker: MockerFixture, mock_add_versioner, author: Author | None, expected: dict
) -> None:
    mocker.patch("git.versioner.factory.add_http_auth", autospec=True, return_value="AUTH")
    add_basic_dulwich_versioner("john", "secret", author=author)
    mock_add_versioner.assert_called_once_with(**expected)


def test_addsshdulwichversioner_valid_builds_ssh_auth(mocker: MockerFixture, mock_add_versioner) -> None:
    mock_auth = mocker.patch("git.versioner.factory.add_ssh_auth", autospec=True, return_value="AUTH")
    add_ssh_dulwich_versioner(ssh_directory="/ssh")
    mock_auth.assert_called_once_with(name="ssh", ssh_directory="/ssh")


def test_addsshdulwichversioner_valid_forwards_auth_to_versioner(mocker: MockerFixture, mock_add_versioner) -> None:
    mocker.patch("git.versioner.factory.add_ssh_auth", autospec=True, return_value="AUTH")
    add_ssh_dulwich_versioner(author=AUTHOR)
    mock_add_versioner.assert_called_once_with(name="dulwich", auth="AUTH", author=AUTHOR)


def test_adddulwichversionerforurl_valid_resolves_auth_from_url(mock_add_auth_for_url, mock_add_versioner) -> None:
    add_dulwich_versioner_for_url(GITHUB_URL, username="john", password="secret", key="v")
    mock_add_auth_for_url.assert_called_once_with(GITHUB_URL, username="john", password="secret", key="v")


def test_adddulwichversionerforurl_valid_forwards_auth_to_versioner(mock_add_auth_for_url, mock_add_versioner) -> None:
    add_dulwich_versioner_for_url(GITHUB_URL)
    mock_add_versioner.assert_called_once_with(name="dulwich", auth="AUTH")


def test_adddulwichversionerforrepository_valid_uses_origin_url(mock_add_auth_for_url, mock_add_versioner) -> None:
    mock_add_versioner.return_value.remote_url.return_value = GITHUB_URL
    add_dulwich_versioner_for_repository("/repo", username="john", password="secret")
    mock_add_auth_for_url.assert_called_once_with(GITHUB_URL, username="john", password="secret")


@pytest.mark.parametrize(
    "error",
    [RemoteNotFoundError("x"), VersionerError("x"), NotAGitRepositoryError("x")],
)
def test_adddulwichversionerforrepository_valid_without_remote_has_no_auth(
    mock_add_versioner, error: Exception
) -> None:
    mock_add_versioner.return_value.remote_url.side_effect = error
    add_dulwich_versioner_for_repository("/repo", author=AUTHOR)
    mock_add_versioner.assert_called_with(name="dulwich", auth=None, author=AUTHOR)


@pytest.mark.parametrize("error", [RemoteNotFoundError("x"), VersionerError("x")])
def test_addversionerforrepositoryremote_valid_without_remote_returns_probe(
    mock_add_versioner, error: Exception
) -> None:
    mock_add_versioner.return_value.remote_url.side_effect = error
    assert compare("is", add_versioner_for_repository_remote("/repo"), mock_add_versioner.return_value)


@pytest.mark.parametrize("url", [SSH_URL, "/local/path"])
def test_addversionerforrepositoryremote_valid_non_http_uses_url_auth(
    mock_add_auth_for_url, mock_add_versioner, url: str
) -> None:
    mock_add_versioner.return_value.remote_url.return_value = url
    add_versioner_for_repository_remote("/repo")
    mock_add_auth_for_url.assert_called_once_with(url, username=None, password=None)


def test_addversionerforrepositoryremote_valid_unknown_http_host_returns_probe(mock_add_versioner) -> None:
    mock_add_versioner.return_value.remote_url.return_value = OTHER_URL
    assert compare("is", add_versioner_for_repository_remote("/repo"), mock_add_versioner.return_value)


@pytest.fixture
def mock_add_credentials(mocker: MockerFixture):
    """Mock of ``add_credentials`` returning credentials with canned auth kwargs.

    Replaces: git.versioner.factory.add_credentials.
    Kind: stub.
    Behaviour: the returned credentials' ``auth_kwargs()`` returns the dict held in
        ``mock.credentials.auth_kwargs.return_value`` (empty until a test sets it).
    Not exercised: reading provider credentials from the environment.
    Scope: function (call history is asserted per test).
    """
    mock = mocker.patch("git.versioner.factory.add_credentials", autospec=True)
    mock.credentials = mocker.NonCallableMagicMock(spec_set=["auth_kwargs"])
    mock.credentials.auth_kwargs.return_value = {}
    mock.return_value = mock.credentials
    return mock


@pytest.mark.parametrize(
    "url, provider",
    [(GITHUB_URL, "github"), ("https://bitbucket.org/o/r.git", "bitbucket")],
)
def test_addversionerforrepositoryremote_valid_http_asks_provider_credentials(
    mock_add_credentials, mock_add_auth_for_url, mock_add_versioner, url: str, provider: str
) -> None:
    mock_add_versioner.return_value.remote_url.return_value = url
    add_versioner_for_repository_remote("/repo")
    mock_add_credentials.assert_called_once_with(provider, auth_type="basic")


def test_addversionerforrepositoryremote_valid_http_without_credentials_returns_probe(
    mock_add_credentials, mock_add_versioner
) -> None:
    mock_add_versioner.return_value.remote_url.return_value = GITHUB_URL
    assert compare("is", add_versioner_for_repository_remote("/repo"), mock_add_versioner.return_value)


def test_addversionerforrepositoryremote_valid_http_with_credentials_builds_basic_auth(
    mock_add_credentials, mock_add_auth_for_url, mock_add_versioner
) -> None:
    mock_add_versioner.return_value.remote_url.return_value = GITHUB_URL
    mock_add_credentials.credentials.auth_kwargs.return_value = {"username": "john", "password": "secret"}
    add_versioner_for_repository_remote("/repo")
    mock_add_auth_for_url.assert_called_once_with(GITHUB_URL, username="john", password="secret")


def test_addtransportversioner_valid_resolves_builder_by_name(mocker: MockerFixture) -> None:
    mock_function = mocker.patch("git.versioner.factory.factory_function", autospec=True)
    add_transport_versioner("dulwich", "basic", username="u")
    mock_function.assert_called_once_with(
        module_name="git.versioner.factory", attribute_name="add_basic_dulwich_versioner"
    )


def test_addtransportversioner_valid_calls_builder_with_kwargs(mocker: MockerFixture) -> None:
    mock_function = mocker.patch("git.versioner.factory.factory_function", autospec=True)
    add_transport_versioner("dulwich", "basic", username="u")
    mock_function.return_value.assert_called_once_with(username="u")
