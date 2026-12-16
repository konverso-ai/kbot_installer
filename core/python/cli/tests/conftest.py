"""Fixtures shared by the cli unit tests."""

from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import create_autospec

import pytest
from click.testing import CliRunner

from cli.commands import _rebuild_database_on_pg_major_change, _run_upgrade, cli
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
    at "/pg"; there is no PostgreSQL version; no data source is being indexed; create_database returns an InternalDatabase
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
    mocks.database.indexing_data_sources.return_value = []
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


# --- __main__ ---
@pytest.fixture
def mock_exit(mocker):
    """Provide a mock of sys.exit as seen by cli.__main__.

    Replaces: cli.__main__.sys.exit.
    Kind: mock.
    Behaviour: records the exit code and does not exit.
    Not exercised: the real process exit.
    Scope: function (a fresh call history per test).
    """
    return mocker.patch("cli.__main__.sys.exit", autospec=True)


@pytest.fixture
def mock_echo(mocker):
    """Provide a mock of click.echo as seen by cli.__main__.

    Replaces: cli.__main__.click.echo.
    Kind: mock.
    Behaviour: records the printed messages.
    Not exercised: the real terminal output.
    Scope: function (a fresh call history per test).
    """
    return mocker.patch("cli.__main__.click.echo", autospec=True)


# --- commands ---
@pytest.fixture
def install_args(dir_args) -> list[str]:
    """Provide a valid 'install' command line.

    Replaces: nothing.
    Kind: data.
    Behaviour: installs product jira at 2025.03-dev into the test directories.
    Not exercised: bundle installs.
    Scope: function (paths are per test).
    """
    return ["install", "-p", "jira", "-v", "2025.03-dev", *dir_args]


@pytest.fixture
def schema_products(mock_commands):
    """Make the dependency graph list kbot before jira.

    Replaces: nothing more than mock_commands.
    Kind: stub.
    Behaviour: the topological order is ["kbot", "jira"].
    Not exercised: real dependency resolution.
    Scope: function (extends mock_commands).
    """
    mock_commands.DependencyGraph.return_value.get_topological_order.return_value = ["kbot", "jira"]
    return mock_commands


@pytest.fixture
def upgrade_args(dir_args, kbot_workarea) -> list[str]:
    """Provide a valid non-interactive 'upgrade' command line on an existing kbot workarea.

    Replaces: nothing.
    Kind: data.
    Behaviour: upgrades product site to 2026.01 without asking for confirmation.
    Not exercised: bundle upgrades.
    Scope: function (paths are per test).
    """
    return ["upgrade", "-p", "site", "-v", "2026.01", "-y", *dir_args]


@pytest.fixture
def run_upgrade(mock_commands, installer_dir, workarea_dir):
    """Provide a function calling _run_upgrade on the test directories.

    Replaces: nothing more than mock_commands.
    Kind: fake.
    Behaviour: forwards keyword overrides (backup_path, skip_python_requirements, with_load, with_learn).
    Not exercised: the click command wrapping _run_upgrade.
    Scope: function (extends mock_commands).

    Returns:
        A callable ``(backup_path=None, *, skip_python_requirements=False, with_learn=False) -> None``.

    """

    def run(backup_path=None, *, skip_python_requirements=False, with_load=True, with_learn=False) -> None:
        _run_upgrade(
            mock_commands.upgradable,
            installer_dir,
            workarea_dir,
            backup_path,
            db_port=5432,
            db_user="u",
            db_password="p",
            db_name="d",
            skip_python_requirements=skip_python_requirements,
            with_load=with_load,
            with_learn=with_learn,
            from_dump=None,
        )

    return run


@pytest.fixture
def rebuild(mock_commands, installer_dir, workarea_dir):
    """Provide a function calling _rebuild_database_on_pg_major_change on the test directories.

    Replaces: nothing more than mock_commands.
    Kind: fake.
    Behaviour: PostgreSQL 16.2 is shipped, the data directory is version 15, major_version returns "16".
    Not exercised: the command wrappers around the rebuild.
    Scope: function (extends mock_commands).

    Returns:
        A callable ``(backup_path) -> None``.

    """
    mock_commands.resolve_pg_version.return_value = "16.2"
    mock_commands.major_version.return_value = "16"
    mock_commands.database.data_major_version.return_value = "15"

    def run(backup_path) -> None:
        _rebuild_database_on_pg_major_change(
            installer_dir, workarea_dir, backup_path, db_port=5432, db_user="u", db_password="p", db_name="d"
        )

    return run


@pytest.fixture
def pg_major_change(mock_commands):
    """Make the upgrade ship PostgreSQL 16.10 on top of a version 11 data directory.

    Replaces: nothing more than mock_commands.
    Kind: stub.
    Behaviour: resolve_pg_version returns "16.10", major_version "16", data_major_version "11".
    Not exercised: reading versions.env or the data directory PG_VERSION file.
    Scope: function (extends mock_commands).
    """
    mock_commands.resolve_pg_version.return_value = "16.10"
    mock_commands.major_version.return_value = "16"
    mock_commands.database.data_major_version.return_value = "11"
    return mock_commands
