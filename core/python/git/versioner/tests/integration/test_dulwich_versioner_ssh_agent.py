"""Integration tests wiring the SSH agent auth to the Dulwich versioner.

Only the Dulwich network calls are patched: the auth object is the real one.
"""

from pathlib import Path

from dulwich.client import LsRemoteResult
from pytest_mock import MockerFixture

from git.versioner.dulwich_versioner import DulwichVersioner
from utils.utils_for_unit_tests import compare

URL = "git@github.com:test/repo.git"


def test_clone_valid_ssh_agent_auth_passes_remote_kwargs(
    mocker: MockerFixture, agent_auth, tmp_path: Path
) -> None:
    mock_clone = mocker.patch("git.versioner.dulwich_versioner.porcelain.clone")
    DulwichVersioner(auth=agent_auth).clone(URL, tmp_path / "clone", branch="main", depth=1)
    mock_clone.assert_called_once_with(
        URL,
        str(tmp_path / "clone"),
        username="git",
        ssh_command=agent_auth.remote_kwargs()["ssh_command"],
        branch="main",
        depth=1,
        errstream=mocker.ANY,
    )


def test_listremotebranches_valid_ssh_agent_auth_passes_remote_kwargs(mocker: MockerFixture, agent_auth) -> None:
    mock_ls_remote = mocker.patch(
        "git.versioner.dulwich_versioner.porcelain.ls_remote",
        return_value=LsRemoteResult(refs={b"refs/heads/main": b"sha1"}, symrefs={}),
    )
    DulwichVersioner(auth=agent_auth).list_remote_branches(URL)
    mock_ls_remote.assert_called_once_with(URL, username="git", ssh_command=agent_auth.remote_kwargs()["ssh_command"])


def test_remoteexists_valid_ssh_agent_auth_reports_existing_remote(mocker: MockerFixture, agent_auth) -> None:
    mocker.patch(
        "git.versioner.dulwich_versioner.porcelain.ls_remote",
        return_value=LsRemoteResult(refs={b"refs/heads/main": b"sha1"}, symrefs={}),
    )
    assert compare("eq", DulwichVersioner(auth=agent_auth).remote_exists(URL), True)
