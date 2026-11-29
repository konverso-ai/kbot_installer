"""Shared fixtures for the git package unit tests."""

from unittest.mock import create_autospec

import pytest
from pytest_mock import MockerFixture

from git.models import GitRepo

# --- auth_factory ---

@pytest.fixture
def mock_add_ssh_auth(mocker: MockerFixture):
    """Provide a strict mock of the SSH auth builder used by the factory.

    Replaces: git.auth_factory.add_ssh_auth.
    Kind: mock.
    Behaviour: returns a sentinel object and records the call.
    Not exercised: real SshAuth construction and key discovery.
    Scope: function (cheap, per-test call recording).
    """
    mock = mocker.patch("git.auth_factory.add_ssh_auth", autospec=True)
    mock.return_value = mocker.sentinel.ssh_auth
    return mock


@pytest.fixture
def mock_add_http_auth(mocker: MockerFixture):
    """Provide a strict mock of the HTTP auth builder used by the factory.

    Replaces: git.auth_factory.add_http_auth.
    Kind: mock.
    Behaviour: returns a sentinel object and records the call.
    Not exercised: real BasicAuth construction.
    Scope: function (cheap, per-test call recording).
    """
    mock = mocker.patch("git.auth_factory.add_http_auth", autospec=True)
    mock.return_value = mocker.sentinel.http_auth
    return mock



# --- models / io / bootstrap ---


@pytest.fixture
def mock_repo() -> GitRepo:
    """Provide a strict mock of a GitRepo exporting one file.

    Replaces: git.models.GitRepo (instance, spec_set).
    Kind: mock.
    Behaviour: ``export()`` returns ``{"conf/a.txt": "content"}``.
    Not exercised: real product/settings serialization.
    Scope: function (mutable call records).
    """
    repo = create_autospec(GitRepo, spec_set=True, instance=True)
    repo.export.return_value = {"conf/a.txt": "content"}
    return repo
