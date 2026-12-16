"""Shared fixtures for the ``auth.ssh`` tests."""

import tempfile
from pathlib import Path

import pytest

from auth.ssh.base import SshAuthBase


# --- ssh_auth ---
@pytest.fixture
def stub_clean_ssh_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove the SSH-related environment variables read by ``auth.ssh.ssh_auth``.

    Replaces: os.environ (SSH_AUTH_SOCK, LD_LIBRARY_PATH entries).
    Kind: stub.
    Behaviour: both variables are unset.
    Not exercised: behaviour of the host environment.
    Scope: function.
    """
    monkeypatch.delenv("SSH_AUTH_SOCK", raising=False)
    monkeypatch.delenv("LD_LIBRARY_PATH", raising=False)


@pytest.fixture
def stub_tempdir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Redirect temporary directories created by ``tempfile`` under ``tmp_path``.

    Replaces: tempfile.tempdir.
    Kind: stub.
    Behaviour: inline private keys are written under the test ``tmp_path``.
    Not exercised: the system temporary directory location.
    Scope: function.
    """
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    return tmp_path


# --- factory ---
@pytest.fixture
def mock_build_module_name(mocker: pytest.MonkeyPatch):
    """Provide a mock of ``build_module_name`` used by ``auth.ssh.factory``.

    Replaces: auth.ssh.factory.build_module_name.
    Kind: mock.
    Behaviour: returns ``"ssh_auth"``.
    Not exercised: the real naming convention.
    Scope: function.
    """
    return mocker.patch("auth.ssh.factory.build_module_name", autospec=True, return_value="ssh_auth")


@pytest.fixture
def mock_build_class_name(mocker: pytest.MonkeyPatch):
    """Provide a mock of ``build_class_name`` used by ``auth.ssh.factory``.

    Replaces: auth.ssh.factory.build_class_name.
    Kind: mock.
    Behaviour: returns ``"SshAuth"``.
    Not exercised: the real naming convention.
    Scope: function.
    """
    return mocker.patch("auth.ssh.factory.build_class_name", autospec=True, return_value="SshAuth")


@pytest.fixture
def mock_factory_function(mocker: pytest.MonkeyPatch):
    """Provide a mock of ``factory_function`` used by ``auth.ssh.factory``.

    Replaces: auth.ssh.factory.factory_function.
    Kind: mock.
    Behaviour: returns a mocked ``SshAuthBase`` subclass whose instances are auto-generated.
    Not exercised: dynamic module import.
    Scope: function.
    """
    mock = mocker.patch("auth.ssh.factory.factory_function", autospec=True)
    mock.return_value = mocker.create_autospec(SshAuthBase)
    return mock
