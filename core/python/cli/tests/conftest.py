"""Fixtures shared by the cli unit tests."""

from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import create_autospec

import pytest
from click.testing import CliRunner

from cli.commands import cli
from database.internal_database import InternalDatabase
from downloadable.bundle_downloadable import LOCAL_BUNDLE_FILE_NAME
from upgradable.installer_upgradable import UpgradeOutcome

_COLLABORATORS = (
    "build_downloadable",
    "build_workarea",
    "validate_license",
    "install_product_python_requirements",
    "build_database",
    "set_admin_password",
    "run_kbot_command",
    "run_kbot_load",
    "run_workarea_script",
    "InstallerUpdatable",
    "WorkareaUpdatable",
    "InstallerUpgradable",
    "resolve_pg_version",
    "prepend_thirdparty_ld_library_path",
    "InstallerService",
    "DependencyGraph",
    "major_version",
    "shutil",
)


# --- commands ---
@pytest.fixture
def mock_commands(mocker, monkeypatch):
    """Provide strict mocks of every collaborator of cli.commands.

    Replaces: cli.commands.build_downloadable, build_workarea, validate_license,
    install_product_python_requirements, build_database, create_database, set_admin_password,
    run_kbot_command, run_kbot_load, run_workarea_script, resolve_db_password,
    resolve_admin_password, resolve_pg_dir_str, resolve_pg_version,
    prepend_thirdparty_ld_library_path, major_version, datetime, shutil, InstallerService,
    DependencyGraph, InstallerUpdatable, WorkareaUpdatable, InstallerUpgradable (all autospec),
    and the PG_DIR / PG_ADMIN_PASSWORD / KBOT_INSTALLER environment variables.
    Kind: mock.
    Behaviour: passwords resolve to ("db-pwd", None) and ("admin-pwd", None); PG_DIR is found
    at "/pg"; there is no PostgreSQL version; create_database returns an InternalDatabase
    mock; the upgrade applies without added or removed products; the clock is 2026-01-02 03:04:05.
    Not exercised: downloads, workarea layout, databases, kbot scripts, file removal, real clock.
    Scope: function (a fresh call history per test).
    """
    monkeypatch.delenv("PG_DIR", raising=False)
    monkeypatch.delenv("KBOT_INSTALLER", raising=False)
    monkeypatch.delenv("PG_ADMIN_PASSWORD", raising=False)
    mocks = SimpleNamespace(**{name: mocker.patch(f"cli.commands.{name}", autospec=True) for name in _COLLABORATORS})
    mocks.create_database = mocker.patch("cli.commands.create_database", autospec=True)
    mocks.resolve_db_password = mocker.patch(
        "cli.commands.resolve_db_password", autospec=True, return_value=("db-pwd", None)
    )
    mocks.resolve_admin_password = mocker.patch(
        "cli.commands.resolve_admin_password", autospec=True, return_value=("admin-pwd", None)
    )
    mocks.resolve_pg_dir_str = mocker.patch("cli.commands.resolve_pg_dir_str", autospec=True, return_value="/pg")
    mocks.resolve_pg_version.return_value = None
    mocks.InstallerUpdatable.return_value.return_value = []
    mocks.database = create_autospec(InternalDatabase, instance=True)
    mocks.create_database.return_value = mocks.database
    mocks.upgradable = mocks.InstallerUpgradable.return_value
    mocks.upgradable.target = "product site 2026.01"
    mocks.upgradable.notes = []
    mocks.upgradable.apply.return_value = UpgradeOutcome(added=[], removed=[], moved_dir=None)
    mocks.datetime = mocker.patch("cli.commands.datetime", autospec=True)
    mocks.datetime.now.return_value.astimezone.return_value = datetime(2026, 1, 2, 3, 4, 5)  # noqa: DTZ001
    return mocks


@pytest.fixture
def run_cli():
    """Provide a function invoking the kbot-installer click group.

    Replaces: nothing.
    Kind: fake.
    Behaviour: runs the real click parser and returns the click Result (output and stderr merged).
    Not exercised: the process entry point (cli.__main__).
    Scope: function (a fresh runner per test).

    Returns:
        A callable ``(*args, input=None) -> click.testing.Result``.
    """
    runner = CliRunner()

    def invoke(*args: str, input: str | None = None):  # noqa: A002
        return runner.invoke(cli, list(args), input=input)

    return invoke


@pytest.fixture
def installer_dir(tmp_path: Path) -> Path:
    """Provide an installer directory path that does not exist yet.

    Replaces: nothing.
    Kind: data.
    Behaviour: a path under tmp_path.
    Not exercised: installer contents.
    Scope: function (tmp_path is per test).
    """
    return tmp_path / "installer"


@pytest.fixture
def workarea_dir(tmp_path: Path) -> Path:
    """Provide a workarea directory path that does not exist yet.

    Replaces: nothing.
    Kind: data.
    Behaviour: a path under tmp_path.
    Not exercised: workarea contents.
    Scope: function (tmp_path is per test).
    """
    return tmp_path / "work"


@pytest.fixture
def kbot_workarea(workarea_dir: Path) -> Path:
    """Create a minimal kbot workarea ('var/products.json') and return it.

    Replaces: nothing.
    Kind: data.
    Behaviour: the directory exists and is recognized as a kbot workarea.
    Not exercised: any real workarea content.
    Scope: function (tmp_path is per test).
    """
    (workarea_dir / "var").mkdir(parents=True)
    (workarea_dir / "var" / "products.json").write_text("[]", encoding="utf-8")
    return workarea_dir


@pytest.fixture
def dir_args(installer_dir: Path, workarea_dir: Path) -> list[str]:
    """Provide the installer and workarea directory options of a command line.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``["-i", <installer_dir>, "-w", <workarea_dir>]``.
    Not exercised: the default directories under the home directory.
    Scope: function (paths are per test).
    """
    return ["-i", str(installer_dir), "-w", str(workarea_dir)]


@pytest.fixture
def bundle_installer_dir(installer_dir: Path) -> Path:
    """Create an installer directory installed from a bundle and return it.

    Replaces: nothing.
    Kind: data.
    Behaviour: the directory holds the local bundle descriptor file.
    Not exercised: the descriptor content.
    Scope: function (tmp_path is per test).
    """
    installer_dir.mkdir()
    (installer_dir / LOCAL_BUNDLE_FILE_NAME).write_text("{}", encoding="utf-8")
    return installer_dir


@pytest.fixture
def call_log(mocker, mock_commands):
    """Provide a manager recording, in order, the calls made to the side-effecting collaborators.

    Replaces: nothing more than mock_commands (attaches its mocks to one parent mock).
    Kind: mock.
    Behaviour: ``call_log.mock_calls`` names are "backup", "scripts", "kbot", "apply", "relink",
    "requirements", "rebuild", "destroy" for the matching collaborator calls.
    Not exercised: the effect of the recorded calls.
    Scope: function (extends mock_commands).
    """
    manager = mocker.NonCallableMagicMock()
    manager.attach_mock(mock_commands.database.backup, "backup")
    manager.attach_mock(mock_commands.database.destroy, "destroy")
    manager.attach_mock(mock_commands.database.rebuild_from_backup, "rebuild")
    manager.attach_mock(mock_commands.run_workarea_script, "scripts")
    manager.attach_mock(mock_commands.run_kbot_command, "kbot")
    manager.attach_mock(mock_commands.upgradable.apply, "apply")
    manager.attach_mock(mock_commands.WorkareaUpdatable, "relink")
    manager.attach_mock(mock_commands.install_product_python_requirements, "requirements")
    return manager
