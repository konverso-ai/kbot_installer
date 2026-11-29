"""Tests for credentials.ssh_utils module."""

import os
from pathlib import Path

import pytest
from pytest_mock import MockerFixture

from credentials import ssh_utils
from utils.utils_for_unit_tests import compare


@pytest.fixture
def stub_key_names(monkeypatch: pytest.MonkeyPatch) -> None:
    """Restrict the recognised SSH key filenames to ``id_test``.

    Replaces: credentials.ssh_utils.DEFAULT_KEY_FILENAMES.
    Kind: stub.
    Behaviour: only ``id_test`` counts as a private key file.
    Not exercised: the real list of default key filenames.
    Scope: function (monkeypatch is function-scoped).
    """
    monkeypatch.setattr(ssh_utils, "DEFAULT_KEY_FILENAMES", ("id_test",))


@pytest.mark.parametrize(
    ("environ", "expected"),
    [
        pytest.param({"SSH_AUTH_SOCK": "/tmp/agent"}, True, id="set"),
        pytest.param({"SSH_AUTH_SOCK": ""}, False, id="empty"),
        pytest.param({}, False, id="unset"),
    ],
)
def test_hassshauthsock_valid_reflects_environment(
    mocker: MockerFixture, environ: dict[str, str], expected: bool
) -> None:
    """Test has_ssh_auth_sock reflects SSH_AUTH_SOCK."""
    mocker.patch.dict(os.environ, environ)

    assert compare("eq", ssh_utils.has_ssh_auth_sock(), expected)


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        pytest.param("id_test", True, id="known-key"),
        pytest.param("other", False, id="unknown-file"),
    ],
)
def test_haslocalsshkey_valid_matches_known_filenames(
    stub_key_names: None, tmp_path: Path, filename: str, expected: bool
) -> None:
    """Test has_local_ssh_key only recognises the default key filenames."""
    (tmp_path / filename).touch()

    assert compare("eq", ssh_utils.has_local_ssh_key(tmp_path), expected)


def test_haslocalsshkey_valid_empty_directory(stub_key_names: None, tmp_path: Path) -> None:
    """Test an empty directory has no key."""
    assert compare("eq", ssh_utils.has_local_ssh_key(tmp_path), False)


def test_haslocalsshkey_valid_defaults_to_home_ssh(
    stub_key_names: None, tmp_path: Path, mocker: MockerFixture
) -> None:
    """Test the default directory is ``~/.ssh``."""
    (tmp_path / ".ssh").mkdir()
    (tmp_path / ".ssh" / "id_test").touch()
    mocker.patch.object(Path, "home", autospec=True, return_value=tmp_path)

    assert compare("eq", ssh_utils.has_local_ssh_key(), True)


@pytest.mark.parametrize(
    ("sock", "key", "expected"),
    [
        pytest.param(True, False, [], id="agent"),
        pytest.param(False, True, [], id="key"),
        pytest.param(
            False,
            False,
            ["SSH private key in ~/.ssh (id_ed25519, id_rsa, ...) or SSH_AUTH_SOCK"],
            id="nothing",
        ),
    ],
)
def test_sshmissingenvvars_valid_reports_missing_source(
    mocker: MockerFixture, sock: bool, key: bool, expected: list[str]
) -> None:
    """Test ssh_missing_env_vars is empty when an agent or key exists."""
    mocker.patch.object(ssh_utils, "has_ssh_auth_sock", autospec=True, return_value=sock)
    mocker.patch.object(ssh_utils, "has_local_ssh_key", autospec=True, return_value=key)

    assert compare("eq", ssh_utils.ssh_missing_env_vars(), expected)


@pytest.mark.parametrize(
    ("sock", "key", "expected"),
    [
        pytest.param(True, True, {"username": "git", "use_agent": True}, id="agent-first"),
        pytest.param(False, True, {"username": "git"}, id="key"),
        pytest.param(False, False, {}, id="nothing"),
    ],
)
def test_sshauthkwargs_valid_prefers_agent(
    mocker: MockerFixture, sock: bool, key: bool, expected: dict[str, object]
) -> None:
    """Test ssh_auth_kwargs prefers the agent, then a key."""
    mocker.patch.object(ssh_utils, "has_ssh_auth_sock", autospec=True, return_value=sock)
    mocker.patch.object(ssh_utils, "has_local_ssh_key", autospec=True, return_value=key)

    assert compare("eq", ssh_utils.ssh_auth_kwargs(), expected)
