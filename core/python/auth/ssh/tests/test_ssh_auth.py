"""Tests for auth.ssh.ssh_auth module."""

import shlex
import stat
from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from auth.ssh.ssh_auth import SSH_ENV_RESET, SshAuth
from utils.utils_for_unit_tests import compare

BASE_COMMAND = "ssh -o StrictHostKeyChecking=accept-new"


def _key_dir(tmp_path: Path, *names: str) -> Path:
    for name in names:
        (tmp_path / name).write_text("key")
    return tmp_path


@pytest.mark.parametrize(
    "attribute, expected",
    [
        ("username", "git"),
        ("strict_host_key_checking", "accept-new"),
        ("use_agent", False),
        ("private_key", None),
    ],
)
def test_sshauth_valid_default_fields(attribute: str, expected: object) -> None:
    auth = SshAuth()
    assert compare("eq", getattr(auth, attribute), expected)


def test_validatesource_invalid_mutually_exclusive_options() -> None:
    with pytest.raises(ValidationError):
        _ = SshAuth(private_key=SecretStr("k"), use_agent=True)


def test_remotekwargs_valid_uses_forwarded_agent(
    monkeypatch: pytest.MonkeyPatch, stub_clean_ssh_env
) -> None:
    monkeypatch.setenv("SSH_AUTH_SOCK", "/agent.sock")
    auth = SshAuth(use_agent=True)
    assert compare("eq", auth.remote_kwargs(), {"username": "git", "ssh_command": BASE_COMMAND})


def test_remotekwargs_invalid_without_agent_socket(stub_clean_ssh_env) -> None:
    auth = SshAuth(use_agent=True)
    with pytest.raises(RuntimeError):
        _ = auth.remote_kwargs()


def test_remotekwargs_valid_uses_local_key_file(tmp_path: Path, stub_clean_ssh_env) -> None:
    auth = SshAuth(ssh_directory=_key_dir(tmp_path, "id_rsa"))
    assert compare("eq", auth.remote_kwargs()["key_filename"], str(tmp_path / "id_rsa"))


def test_remotekwargs_valid_uses_inline_private_key(stub_clean_ssh_env, stub_tempdir) -> None:
    auth = SshAuth(private_key=SecretStr("inline"))
    assert compare("eq", Path(auth.remote_kwargs()["key_filename"]).read_text(), "inline")


def test_remotekwargs_invalid_when_no_local_key(tmp_path: Path, stub_clean_ssh_env) -> None:
    auth = SshAuth(ssh_directory=tmp_path)
    with pytest.raises(FileNotFoundError):
        _ = auth.remote_kwargs()


@pytest.mark.parametrize(
    "names, expected",
    [
        pytest.param(("id_rsa",), "id_rsa", id="single"),
        pytest.param(("id_rsa", "id_ed25519"), "id_ed25519", id="first-listed-wins"),
    ],
)
def test_keypath_valid_resolves_local_key(tmp_path: Path, names: tuple, expected: str) -> None:
    auth = SshAuth(ssh_directory=_key_dir(tmp_path, *names))
    assert compare("eq", auth.key_path, tmp_path / expected)


def test_keypath_valid_is_cached(tmp_path: Path) -> None:
    auth = SshAuth(ssh_directory=_key_dir(tmp_path, "id_rsa"))
    first = auth.key_path
    assert compare("is", auth.key_path, first)


def test_keypath_valid_inline_key_is_private(stub_tempdir) -> None:
    auth = SshAuth(private_key=SecretStr("inline"))
    assert compare("eq", stat.S_IMODE(auth.key_path.stat().st_mode), 0o600)


def test_keypath_invalid_in_agent_mode() -> None:
    auth = SshAuth(use_agent=True)
    with pytest.raises(RuntimeError):
        _ = auth.key_path


def test_keypath_invalid_when_resolution_leaves_no_path(mocker: pytest.MonkeyPatch) -> None:
    mocker.patch.object(SshAuth, "_resolve_key_path", autospec=True)
    auth = SshAuth()
    with pytest.raises(RuntimeError):
        _ = auth.key_path


@pytest.mark.parametrize(
    "ld_library_path, expected",
    [
        pytest.param("/lib", f"{SSH_ENV_RESET} {BASE_COMMAND}", id="set"),
        pytest.param("", BASE_COMMAND, id="empty"),
    ],
)
def test_gitsshcommand_valid_handles_ld_library_path(
    monkeypatch: pytest.MonkeyPatch, ld_library_path: str, expected: str
) -> None:
    monkeypatch.setenv("LD_LIBRARY_PATH", ld_library_path)
    auth = SshAuth(use_agent=True)
    assert compare("eq", auth.git_ssh_command(), expected)


def test_gitsshcommand_valid_unset_ld_library_path(stub_clean_ssh_env) -> None:
    auth = SshAuth(use_agent=True, strict_host_key_checking="no")
    assert compare("eq", auth.git_ssh_command(), "ssh -o StrictHostKeyChecking=no")


@pytest.mark.parametrize("directory", ["keys", "my keys"])
def test_gitsshcommand_valid_includes_quoted_key_file(
    tmp_path: Path, stub_clean_ssh_env, directory: str
) -> None:
    key_dir = tmp_path / directory
    key_dir.mkdir()
    auth = SshAuth(ssh_directory=_key_dir(key_dir, "id_rsa"))
    expected = f"{BASE_COMMAND} -i {shlex.quote(str(key_dir / 'id_rsa'))}"
    assert compare("eq", auth.git_ssh_command(), expected)


def test_gitclienvironment_valid_sets_git_ssh_command(stub_clean_ssh_env) -> None:
    auth = SshAuth(use_agent=True)
    assert compare("eq", auth.git_cli_environment({})["GIT_SSH_COMMAND"], BASE_COMMAND)


def test_gitclienvironment_valid_keeps_base_env(stub_clean_ssh_env) -> None:
    auth = SshAuth(use_agent=True)
    assert compare("eq", auth.git_cli_environment({"A": "1"})["A"], "1")


def test_gitclienvironment_valid_does_not_mutate_base_env(stub_clean_ssh_env) -> None:
    auth = SshAuth(use_agent=True)
    base = {"A": "1"}
    _ = auth.git_cli_environment(base)
    assert compare("eq", base, {"A": "1"})


def test_gitclienvironment_valid_defaults_to_process_environment(
    monkeypatch: pytest.MonkeyPatch, stub_clean_ssh_env
) -> None:
    monkeypatch.setenv("KB_SSH_TEST", "yes")
    auth = SshAuth(use_agent=True)
    assert compare("eq", auth.git_cli_environment()["KB_SSH_TEST"], "yes")


def test_enter_valid_returns_self(stub_tempdir) -> None:
    auth = SshAuth(private_key=SecretStr("inline"))
    assert compare("is", auth.__enter__(), auth)


def test_enter_valid_materializes_inline_key(stub_tempdir) -> None:
    auth = SshAuth(private_key=SecretStr("inline"))
    assert compare("eq", auth.__enter__().key_path.is_file(), True)


def test_enter_valid_without_inline_key_creates_nothing() -> None:
    auth = SshAuth()
    _ = auth.__enter__()
    assert compare("is", auth._tmpdir, None)


def test_exit_valid_removes_temp_key(stub_tempdir) -> None:
    auth = SshAuth(private_key=SecretStr("inline"))
    path = auth.__enter__().key_path
    auth.__exit__(None, None, None)
    assert compare("eq", path.exists(), False)


def test_exit_valid_forgets_key_path(stub_tempdir) -> None:
    auth = SshAuth(private_key=SecretStr("inline"))
    _ = auth.__enter__()
    auth.__exit__(None, None, None)
    assert compare("is", auth._key_path, None)


def test_exit_valid_without_temp_dir_is_noop() -> None:
    auth = SshAuth()
    assert compare("is", auth.__exit__(None, None, None), None)
