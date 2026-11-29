"""Shared fixtures for the credentials tests."""

from unittest.mock import NonCallableMock

import pytest
from pytest_mock import MockerFixture

ENV_VARS = (
    "NEXUS_USERNAME",
"NEXUS_USER",
"NEXUS_PASSWORD",
"VAULT_ADDR",
"VAULT_TOKEN",
"AWS_DEFAULT_REGION",
"ENDPOINT_URL",
"MAX_POOL_CONNECTIONS",
"RETRY_MAX_ATTEMPTS",
"OCI_REGION",
"OCI_CONFIG_PROFILE",
"OCI_AUTH_METHOD",
"BUNDLE_CREDENTIAL_TYPE",
"BUNDLE_AZURE_BLOB_URL",
"BUNDLE_PROVIDER",
"SSH_AUTH_SOCK",
)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove every environment variable read by the credentials of this directory.

    Replaces: os.environ (credential variables only).
    Kind: stub.
    Behaviour: the credential variables are unset so settings classes only see test input.
    Not exercised: values coming from the real process environment.
    Scope: function (monkeypatch is function-scoped).
    """
    for name in ENV_VARS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def mock_factory_method(mocker: MockerFixture) -> NonCallableMock:
    """Patch ``factory_method`` as used by ``credentials.factory``.

    Replaces: credentials.factory.factory_method.
    Kind: mock.
    Behaviour: returns a canned credentials object.
    Not exercised: the real naming-convention loader.
    Scope: function (fresh call history per test).
    """
    mock = mocker.patch("credentials.factory.factory_method", autospec=True)
    mock.return_value = "by-name"
    return mock


@pytest.fixture
def mock_factory_function(mocker: MockerFixture) -> NonCallableMock:
    """Patch ``factory_function`` and ``snake_to_pascal`` as used by ``credentials.factory``.

    Replaces: credentials.factory.factory_function, credentials.factory.snake_to_pascal.
    Kind: mock.
    Behaviour: the class name is ``SshGithubCredentials`` and the class builds ``"instance"``.
    Not exercised: real module import and name conversion.
    Scope: function (fresh call history per test).
    """
    mocker.patch("credentials.factory.snake_to_pascal", autospec=True, return_value="SshGithubCredentials")
    mock = mocker.patch("credentials.factory.factory_function", autospec=True)
    mock.return_value = mocker.create_autospec(lambda **_kwargs: None, return_value="instance")
    return mock
