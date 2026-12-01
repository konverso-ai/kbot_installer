"""Shared fixtures for the credentials tests."""

import pytest

ENV_VARS = (
    "BITBUCKET_USERNAME",
"BITBUCKET_PASSWORD",
"BITBUCKET_APP_PASSWORD",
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
