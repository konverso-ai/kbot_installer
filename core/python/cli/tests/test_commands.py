"""Tests for cli.commands module."""

import os
from pathlib import Path
from unittest.mock import call

import click
import pytest

from cli.commands import (
    _app_db_settings,
    _check_kbot_workarea,
    _check_upgrade_options,
    _rebuild_database_on_pg_major_change,
    _resolve_backup_path,
    _resolve_pg_dir,
    _resolve_upgrade_backup_path,
    _run_upgrade,
    cli,
)
from database.base import DbSettings
from storage.base import StorageBackendEnum
from updatable.factory import UpdatableName
from upgradable.errors import UpgradeError
from upgradable.installer_upgradable import UpgradeOutcome
from utils.utils_for_unit_tests import compare

# ---------------------------------------------------------------- group


def test_cli_valid_shows_help_without_subcommand(run_cli) -> None:
    assert compare("in", "Kbot Installer", run_cli().output)


def test_cli_valid_short_help_equals_long_help(run_cli) -> None:
    assert compare("eq", run_cli("-h").output, run_cli("--help").output)


def test_cli_valid_prints_version(run_cli) -> None:
    assert compare("in", "kbot-installer, version 0.1.0", run_cli("--version").output)


def test_cli_valid_exposes_expected_commands() -> None:
    expected = {"download", "list", "install", "update", "upgrade", "uninstall", "load", "learn", "set-admin-password"}
    assert compare("eq", set(cli.commands), expected)


# ---------------------------------------------------------------- download


@pytest.mark.parametrize(
    ("args", "message"),
    [
        pytest.param(["-v", "1"], "Option '-p/--product' is required when installing a product.", id="product"),
        pytest.param(
            ["-b", "bun"], "Option '-p/--product' is required when installing from a bundle.", id="bundle-product"
        ),
        pytest.param(
            ["-p", "jira"],
            "Option '-v/--version' is required when downloading a product without '-b/--bundle'.",
            id="version",
        ),
    ],
)
def test_download_invalid_missing_option(run_cli, mock_commands, installer_dir, args, message) -> None:
    assert compare("in", message, run_cli("download", "-i", str(installer_dir), *args).output)


@pytest.mark.parametrize(
    ("extra", "kwargs"),
    [
        pytest.param([], {}, id="defaults"),
        pytest.param(["-r"], {"include_dependencies": False}, id="no-rec"),
        pytest.param(["-V"], {"verbose": True}, id="verbose"),
        pytest.param(["--provider", "github"], {"provider": ("github",)}, id="provider"),
        pytest.param(["--storage", "s3"], {"storage_backend": StorageBackendEnum.S3}, id="storage"),
    ],
)
def test_download_valid_builds_downloadable(run_cli, mock_commands, installer_dir, extra, kwargs) -> None:
    run_cli("download", "-i", str(installer_dir), "-p", "jira", "-v", "2025.03", *extra)
    expected = {
        "product": "jira",
        "version": "2025.03",
        "bundle": None,
        "installer_path": installer_dir,
        "provider": (),
        "storage_backend": StorageBackendEnum.NEXUS,
        "include_dependencies": True,
        "verbose": False,
    } | kwargs
    mock_commands.build_downloadable.assert_called_once_with(**expected)


def test_download_valid_bundle_needs_no_version(run_cli, mock_commands, installer_dir) -> None:
    result = run_cli("download", "-i", str(installer_dir), "-p", "kbot", "-b", "bun")
    assert compare("eq", result.exit_code, 0)


def test_download_valid_downloads_into_installer_dir(run_cli, mock_commands, installer_dir) -> None:
    run_cli("download", "-i", str(installer_dir), "-p", "jira", "-v", "2025.03")
    mock_commands.build_downloadable.return_value.download.assert_called_once_with(installer_dir)


def test_download_invalid_failure_aborts(run_cli, mock_commands, installer_dir) -> None:
    mock_commands.build_downloadable.side_effect = RuntimeError("boom")
    result = run_cli("download", "-i", str(installer_dir), "-p", "jira", "-v", "2025.03")
    assert compare("eq", result.exit_code, 1)


def test_download_invalid_failure_reports_error(run_cli, mock_commands, installer_dir) -> None:
    mock_commands.build_downloadable.side_effect = RuntimeError("boom")
    result = run_cli("download", "-i", str(installer_dir), "-p", "jira", "-v", "2025.03")
    assert compare("in", "Error installing product: boom", result.output)


# ---------------------------------------------------------------- list


def test_list_valid_reports_missing_installer_dir(run_cli, mock_commands, installer_dir) -> None:
    result = run_cli("list", "-i", str(installer_dir))
    assert compare("in", "Installer directory does not exist. No products installed.", result.output)


def test_list_valid_prints_products(run_cli, mock_commands, installer_dir) -> None:
    installer_dir.mkdir()
    mock_commands.InstallerService.return_value.list_products.return_value = "prod-list"
    assert compare("in", "prod-list", run_cli("list", "-i", str(installer_dir)).output)


@pytest.mark.parametrize(
    ("extra", "expected"),
    [
        pytest.param([], {"as_tree": False, "verbose": False}, id="flat"),
        pytest.param(["--tree", "-v"], {"as_tree": True, "verbose": True}, id="tree-verbose"),
    ],
)
def test_list_valid_forwards_display_options(run_cli, mock_commands, installer_dir, extra, expected) -> None:
    installer_dir.mkdir()
    run_cli("list", "-i", str(installer_dir), *extra)
    mock_commands.InstallerService.return_value.list_products.assert_called_once_with(**expected)


def test_list_invalid_failure_reports_error(run_cli, mock_commands, installer_dir) -> None:
    mock_commands.InstallerService.side_effect = RuntimeError("boom")
    assert compare("in", "Error listing products: boom", run_cli("list", "-i", str(installer_dir)).output)


def test_list_invalid_failure_aborts(run_cli, mock_commands, installer_dir) -> None:
    mock_commands.InstallerService.side_effect = RuntimeError("boom")
    assert compare("eq", run_cli("list", "-i", str(installer_dir)).exit_code, 1)


# ---------------------------------------------------------------- install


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


def test_install_invalid_requires_version_without_bundle(run_cli, mock_commands, dir_args) -> None:
    result = run_cli("install", "-p", "jira", *dir_args)
    assert compare("in", "Option '-v/--version' is required when installing a product without", result.output)


def test_install_valid_exits_zero(run_cli, mock_commands, install_args) -> None:
    assert compare("eq", run_cli(*install_args).exit_code, 0)


def test_install_valid_bundle_needs_no_version(run_cli, mock_commands, dir_args) -> None:
    assert compare("eq", run_cli("install", "-p", "kbot", "-b", "bun", *dir_args).exit_code, 0)


def test_install_valid_reports_success(run_cli, mock_commands, install_args) -> None:
    assert compare("in", "Installation completed successfully.", run_cli(*install_args).output)


def test_install_valid_downloads_with_dependencies(run_cli, mock_commands, install_args, installer_dir) -> None:
    run_cli(*install_args)
    mock_commands.build_downloadable.assert_called_once_with(
        product="jira",
        version="2025.03-dev",
        bundle=None,
        installer_path=installer_dir,
        provider=(),
        storage_backend=StorageBackendEnum.NEXUS,
        include_dependencies=True,
        verbose=False,
    )


def test_install_valid_runs_download(run_cli, mock_commands, install_args, installer_dir) -> None:
    run_cli(*install_args)
    mock_commands.build_downloadable.return_value.download.assert_called_once_with(installer_dir)


def test_install_valid_builds_workarea(run_cli, mock_commands, install_args, installer_dir, workarea_dir) -> None:
    run_cli(*install_args)
    mock_commands.build_workarea.assert_called_once_with(installer_path=installer_dir, workarea_path=workarea_dir)


def test_install_valid_installs_workarea(run_cli, mock_commands, install_args) -> None:
    run_cli(*install_args)
    mock_commands.build_workarea.return_value.install.assert_called_once_with()


def test_install_valid_validates_license(run_cli, mock_commands, install_args, workarea_dir) -> None:
    run_cli(*install_args)
    mock_commands.validate_license.assert_called_once_with(workarea_dir)


def test_install_valid_installs_python_requirements(run_cli, mock_commands, install_args, installer_dir) -> None:
    run_cli(*install_args)
    mock_commands.install_product_python_requirements.assert_called_once_with(installer_dir)


def test_install_valid_skips_python_requirements(run_cli, mock_commands, install_args) -> None:
    run_cli(*install_args, "--skip-python-requirements")
    mock_commands.install_product_python_requirements.assert_not_called()


def test_install_valid_builds_database(run_cli, schema_products, install_args, installer_dir, workarea_dir) -> None:
    run_cli(*install_args)
    schema_products.build_database.assert_called_once_with(
        schema_paths=[
            installer_dir / "kbot" / "db" / "init" / "db_schema.sql",
            installer_dir / "jira" / "db" / "init" / "db_schema.sql",
        ],
        db_host=None,
        db_port=5432,
        db_user="kbot_db_user",
        password="db-pwd",
        db_name="kbot_db",
        workarea_path=workarea_dir,
        pg_dir=Path("/pg"),
        admin_password="postgres",
    )


def test_install_valid_uses_pg_admin_password_env(run_cli, mock_commands, install_args, monkeypatch) -> None:
    monkeypatch.setenv("PG_ADMIN_PASSWORD", "secret")
    run_cli(*install_args)
    assert compare("eq", mock_commands.build_database.call_args.kwargs["admin_password"], "secret")


def test_install_valid_prefers_pg_dir_env(run_cli, mock_commands, install_args, monkeypatch) -> None:
    monkeypatch.setenv("PG_DIR", "/env-pg")
    run_cli(*install_args)
    assert compare("eq", mock_commands.build_database.call_args.kwargs["pg_dir"], Path("/env-pg"))


def test_install_valid_reports_generated_db_password(run_cli, mock_commands, install_args) -> None:
    mock_commands.resolve_db_password.return_value = ("gen", "gen")
    assert compare("in", "Generated database password for 'kbot_db_user': gen", run_cli(*install_args).output)


def test_install_valid_loads_users_only_by_default(run_cli, mock_commands, install_args, workarea_dir) -> None:
    run_cli(*install_args)
    mock_commands.run_kbot_load.assert_called_once_with(workarea_dir, "--profiles")


def test_install_valid_loads_all_data_with_load(run_cli, mock_commands, install_args, workarea_dir) -> None:
    run_cli(*install_args, "--with-load")
    mock_commands.run_kbot_command.assert_called_once_with(workarea_dir, "load")


def test_install_valid_learns_with_learn(run_cli, mock_commands, install_args, workarea_dir) -> None:
    run_cli(*install_args, "--with-learn")
    mock_commands.run_kbot_command.assert_called_once_with(workarea_dir, "learn")


def test_install_valid_sets_admin_password(run_cli, mock_commands, install_args) -> None:
    run_cli(*install_args)
    expected = DbSettings(
        host="localhost",
        port=5432,
        database="kbot_db",
        user="kbot_db_user",
        password="db-pwd",
        psql_path=Path("/pg/bin/psql"),
        schema_paths=[],
    )
    mock_commands.set_admin_password.assert_called_once_with(expected, "admin-pwd")


def test_install_valid_uses_external_database_host(run_cli, mock_commands, install_args) -> None:
    run_cli(*install_args, "--db-host", "db.example.com")
    assert compare("eq", mock_commands.set_admin_password.call_args.args[0].host, "db.example.com")


def test_install_valid_reports_generated_admin_password(run_cli, mock_commands, install_args) -> None:
    mock_commands.resolve_admin_password.return_value = ("gen", "gen")
    assert compare("in", "Generated kbot admin password: gen", run_cli(*install_args).output)


def test_install_invalid_existing_workarea_aborts(run_cli, mock_commands, install_args, workarea_dir) -> None:
    workarea_dir.mkdir()
    assert compare("eq", run_cli(*install_args).exit_code, 1)


def test_install_invalid_existing_workarea_is_reported(run_cli, mock_commands, install_args, workarea_dir) -> None:
    workarea_dir.mkdir()
    assert compare("in", "already exists. Installation cancelled.", run_cli(*install_args).output)


def test_install_invalid_existing_workarea_downloads_nothing(
    run_cli, mock_commands, install_args, workarea_dir
) -> None:
    workarea_dir.mkdir()
    run_cli(*install_args)
    mock_commands.build_downloadable.assert_not_called()


def test_install_valid_force_recreate_removes_workarea(run_cli, mock_commands, install_args, workarea_dir) -> None:
    workarea_dir.mkdir()
    run_cli(*install_args, "--force-recreate")
    mock_commands.shutil.rmtree.assert_called_once_with(workarea_dir)


def test_install_valid_force_recreate_is_reported(run_cli, mock_commands, install_args, workarea_dir) -> None:
    workarea_dir.mkdir()
    assert compare("in", "Deleting existing workarea directory", run_cli(*install_args, "--force-recreate").output)


def test_install_invalid_failure_reports_error(run_cli, mock_commands, install_args) -> None:
    mock_commands.build_downloadable.side_effect = RuntimeError("boom")
    assert compare("in", "Error installing product: boom", run_cli(*install_args).output)


def test_install_invalid_failure_aborts(run_cli, mock_commands, install_args) -> None:
    mock_commands.build_downloadable.side_effect = RuntimeError("boom")
    assert compare("eq", run_cli(*install_args).exit_code, 1)


def test_install_invalid_missing_postgres_is_usage_error(run_cli, mock_commands, install_args) -> None:
    mock_commands.resolve_pg_dir_str.return_value = None
    assert compare("eq", run_cli(*install_args).exit_code, 2)


def test_install_invalid_missing_postgres_is_reported(run_cli, mock_commands, install_args) -> None:
    mock_commands.resolve_pg_dir_str.return_value = None
    assert compare("in", "Unable to locate PostgreSQL", run_cli(*install_args).output)


def test_install_invalid_click_abort_is_not_reported_as_error(run_cli, mock_commands, install_args) -> None:
    mock_commands.validate_license.side_effect = click.Abort()
    assert compare("not_in", "Error installing product", run_cli(*install_args).output)


# ---------------------------------------------------------------- update


def test_update_invalid_requires_a_target(run_cli, mock_commands, dir_args) -> None:
    assert compare("in", "Nothing to update", run_cli("update", *dir_args).output)


def test_update_invalid_requires_a_target_exit_code(run_cli, mock_commands, dir_args) -> None:
    assert compare("eq", run_cli("update", *dir_args).exit_code, 2)


def test_update_valid_updates_installer(run_cli, mock_commands, dir_args, installer_dir) -> None:
    run_cli("update", "--installer", *dir_args)
    mock_commands.InstallerUpdatable.assert_called_once_with(
        installer_path=installer_dir, storage_backend=StorageBackendEnum.NEXUS, verbose=False
    )


def test_update_valid_runs_installer_update(run_cli, mock_commands, dir_args) -> None:
    run_cli("update", "--installer", *dir_args)
    mock_commands.InstallerUpdatable.return_value.assert_called_once_with()


def test_update_valid_reports_success(run_cli, mock_commands, dir_args) -> None:
    assert compare("in", "Update completed successfully.", run_cli("update", "--installer", *dir_args).output)


def test_update_invalid_failed_products_abort(run_cli, mock_commands, dir_args) -> None:
    mock_commands.InstallerUpdatable.return_value.return_value = ["a", "b"]
    assert compare("eq", run_cli("update", "--installer", *dir_args).exit_code, 1)


def test_update_invalid_failed_products_are_reported(run_cli, mock_commands, dir_args) -> None:
    mock_commands.InstallerUpdatable.return_value.return_value = ["a", "b"]
    assert compare("in", "Update finished with errors for: a, b", run_cli("update", "--installer", *dir_args).output)


def test_update_valid_builds_workarea(run_cli, mock_commands, dir_args, installer_dir, workarea_dir) -> None:
    run_cli("update", "--workarea", *dir_args)
    mock_commands.build_workarea.assert_called_once_with(installer_path=installer_dir, workarea_path=workarea_dir)


@pytest.mark.parametrize(
    ("how", "prompts"),
    [
        pytest.param("interactive", True, id="interactive"),
        pytest.param("repair", False, id="repair"),
    ],
)
def test_update_valid_only_interactive_mode_prompts(run_cli, mock_commands, dir_args, how, prompts) -> None:
    run_cli("update", "--workarea", "--how", how, *dir_args)
    assert compare("eq", mock_commands.build_workarea.return_value.update_mode, prompts)


def test_update_valid_applies_workarea_strategy(run_cli, mock_commands, dir_args) -> None:
    run_cli("update", "--workarea", "--how", "repair", *dir_args)
    mock_commands.WorkareaUpdatable.assert_called_once_with(
        installable=mock_commands.build_workarea.return_value, mode=UpdatableName.REPAIR
    )


def test_update_valid_installs_python_requirements(run_cli, mock_commands, dir_args, installer_dir) -> None:
    run_cli("update", "--installer", *dir_args)
    mock_commands.install_product_python_requirements.assert_called_once_with(installer_dir)


def test_update_valid_skips_python_requirements(run_cli, mock_commands, dir_args) -> None:
    run_cli("update", "--installer", "--skip-python-requirements", *dir_args)
    mock_commands.install_product_python_requirements.assert_not_called()


def test_update_invalid_failure_reports_error(run_cli, mock_commands, dir_args) -> None:
    mock_commands.WorkareaUpdatable.side_effect = RuntimeError("boom")
    assert compare("in", "Error updating: boom", run_cli("update", "--workarea", *dir_args).output)


def test_update_invalid_failure_aborts(run_cli, mock_commands, dir_args) -> None:
    mock_commands.WorkareaUpdatable.side_effect = RuntimeError("boom")
    assert compare("eq", run_cli("update", "--workarea", *dir_args).exit_code, 1)


def test_update_invalid_failure_reports_failed_products(run_cli, mock_commands, dir_args) -> None:
    mock_commands.InstallerUpdatable.return_value.return_value = ["a"]
    mock_commands.WorkareaUpdatable.side_effect = RuntimeError("boom")
    result = run_cli("update", "--installer", "--workarea", *dir_args)
    assert compare("in", "Update finished with errors for: a", result.output)


# ---------------------------------------------------------------- load


@pytest.mark.parametrize(
    ("extra", "options"),
    [
        pytest.param([], (), id="everything"),
        pytest.param(["--profiles"], ("--profiles",), id="long-flag"),
        pytest.param(["-l", "-i"], ("--labels", "--intentions"), id="short-flags"),
        pytest.param(["--workflow"], ("--workflow",), id="flag-without-short"),
        pytest.param(["-M"], ("--mcp-configurations",), id="dashed-name"),
        pytest.param(["--products", "jira", "--products", "ithd"], ("--products", "jira", "ithd"), id="products"),
        pytest.param(["--with-customer"], ("--with-customer",), id="customer"),
    ],
)
def test_load_valid_forwards_options(run_cli, mock_commands, workarea_dir, extra, options) -> None:
    run_cli("load", "-w", str(workarea_dir), *extra)
    mock_commands.run_kbot_load.assert_called_once_with(workarea_dir, *options)


def test_load_valid_reports_success(run_cli, mock_commands, workarea_dir) -> None:
    assert compare("in", "Load completed successfully.", run_cli("load", "-w", str(workarea_dir)).output)


def test_load_invalid_failure_reports_error(run_cli, mock_commands, workarea_dir) -> None:
    mock_commands.run_kbot_load.side_effect = RuntimeError("boom")
    assert compare("in", "Error loading data: boom", run_cli("load", "-w", str(workarea_dir)).output)


def test_load_invalid_failure_aborts(run_cli, mock_commands, workarea_dir) -> None:
    mock_commands.run_kbot_load.side_effect = RuntimeError("boom")
    assert compare("eq", run_cli("load", "-w", str(workarea_dir)).exit_code, 1)


# ---------------------------------------------------------------- learn


def test_learn_valid_runs_learn(run_cli, mock_commands, workarea_dir) -> None:
    run_cli("learn", "-w", str(workarea_dir))
    mock_commands.run_kbot_command.assert_called_once_with(workarea_dir, "learn")


def test_learn_valid_reports_success(run_cli, mock_commands, workarea_dir) -> None:
    assert compare("in", "Learn completed successfully.", run_cli("learn", "-w", str(workarea_dir)).output)


def test_learn_invalid_failure_reports_error(run_cli, mock_commands, workarea_dir) -> None:
    mock_commands.run_kbot_command.side_effect = RuntimeError("boom")
    assert compare("in", "Error learning models: boom", run_cli("learn", "-w", str(workarea_dir)).output)


def test_learn_invalid_failure_aborts(run_cli, mock_commands, workarea_dir) -> None:
    mock_commands.run_kbot_command.side_effect = RuntimeError("boom")
    assert compare("eq", run_cli("learn", "-w", str(workarea_dir)).exit_code, 1)


# ---------------------------------------------------------------- set-admin-password


def test_setadminpassword_valid_sets_password(run_cli, mock_commands, installer_dir) -> None:
    run_cli("set-admin-password", "-i", str(installer_dir))
    expected = DbSettings(
        host="localhost",
        port=5432,
        database="kbot_db",
        user="kbot_db_user",
        password="db-pwd",
        psql_path=Path("/pg/bin/psql"),
        schema_paths=[],
    )
    mock_commands.set_admin_password.assert_called_once_with(expected, "admin-pwd")


def test_setadminpassword_valid_uses_given_host(run_cli, mock_commands, installer_dir) -> None:
    run_cli("set-admin-password", "-i", str(installer_dir), "--db-host", "db.example.com")
    assert compare("eq", mock_commands.set_admin_password.call_args.args[0].host, "db.example.com")


def test_setadminpassword_valid_reports_success(run_cli, mock_commands, installer_dir) -> None:
    result = run_cli("set-admin-password", "-i", str(installer_dir))
    assert compare("in", "Admin password set successfully.", result.output)


def test_setadminpassword_valid_reports_generated_password(run_cli, mock_commands, installer_dir) -> None:
    mock_commands.resolve_admin_password.return_value = ("gen", "gen")
    result = run_cli("set-admin-password", "-i", str(installer_dir), "--no-admin-password")
    assert compare("in", "Generated kbot admin password: gen", result.output)


def test_setadminpassword_invalid_missing_postgres_is_usage_error(run_cli, mock_commands, installer_dir) -> None:
    mock_commands.resolve_pg_dir_str.return_value = None
    assert compare("eq", run_cli("set-admin-password", "-i", str(installer_dir)).exit_code, 2)


def test_setadminpassword_invalid_failure_reports_error(run_cli, mock_commands, installer_dir) -> None:
    mock_commands.set_admin_password.side_effect = RuntimeError("boom")
    result = run_cli("set-admin-password", "-i", str(installer_dir))
    assert compare("in", "Error setting admin password: boom", result.output)


def test_setadminpassword_invalid_failure_aborts(run_cli, mock_commands, installer_dir) -> None:
    mock_commands.set_admin_password.side_effect = RuntimeError("boom")
    assert compare("eq", run_cli("set-admin-password", "-i", str(installer_dir)).exit_code, 1)


# ---------------------------------------------------------------- uninstall


def test_uninstall_invalid_requires_kbot_workarea(run_cli, mock_commands, dir_args) -> None:
    assert compare("in", "is not a kbot workarea directory", run_cli("uninstall", *dir_args).output)


def test_uninstall_invalid_backup_inside_workarea(run_cli, mock_commands, dir_args, kbot_workarea) -> None:
    result = run_cli("uninstall", *dir_args, "--backup-file", str(kbot_workarea / "dump.sql"))
    assert compare("in", "must be outside the workarea", result.output)


def test_uninstall_invalid_declined_confirmation_aborts(run_cli, mock_commands, dir_args, kbot_workarea) -> None:
    assert compare("eq", run_cli("uninstall", *dir_args, input="n\n").exit_code, 1)


def test_uninstall_invalid_declined_confirmation_removes_nothing(
    run_cli, mock_commands, dir_args, kbot_workarea
) -> None:
    run_cli("uninstall", *dir_args, input="n\n")
    mock_commands.shutil.rmtree.assert_not_called()


def test_uninstall_valid_reports_success(run_cli, mock_commands, dir_args, kbot_workarea) -> None:
    assert compare("in", "Uninstallation completed successfully.", run_cli("uninstall", *dir_args, "-y").output)


def test_uninstall_valid_internal_database_is_described(run_cli, mock_commands, dir_args, kbot_workarea) -> None:
    assert compare("in", "the internal database under", run_cli("uninstall", *dir_args, "-y").output)


def test_uninstall_valid_external_database_is_described(run_cli, mock_commands, dir_args, kbot_workarea) -> None:
    output = run_cli("uninstall", *dir_args, "-y", "--db-host", "db.example.com").output
    assert compare("in", "in the external database 'kbot_db' on 'db.example.com'", output)


def test_uninstall_valid_warns_without_backup(run_cli, mock_commands, dir_args, kbot_workarea) -> None:
    assert compare("in", "will NOT be backed up", run_cli("uninstall", *dir_args, "-y").output)


def test_uninstall_valid_creates_database_backend(
    run_cli, mock_commands, dir_args, kbot_workarea, installer_dir
) -> None:
    run_cli("uninstall", *dir_args, "-y")
    mock_commands.create_database.assert_called_once_with(
        db_host=None,
        db_port=5432,
        db_user="kbot_db_user",
        password="db-pwd",
        db_name="kbot_db",
        workarea_path=kbot_workarea,
        pg_dir=Path("/pg"),
    )


def test_uninstall_valid_prepends_thirdparty_libraries(
    run_cli, mock_commands, dir_args, kbot_workarea, installer_dir
) -> None:
    run_cli("uninstall", *dir_args, "-y")
    mock_commands.prepend_thirdparty_ld_library_path.assert_called_once_with(installer_dir)


def test_uninstall_valid_backs_up_before_removing(run_cli, mock_commands, dir_args, kbot_workarea, tmp_path) -> None:
    run_cli("uninstall", *dir_args, "-y", "--backup-file", str(tmp_path / "dump.sql"))
    mock_commands.database.backup.assert_called_once_with((tmp_path / "dump.sql").resolve())


def test_uninstall_valid_warns_when_nothing_to_back_up(
    run_cli, mock_commands, dir_args, kbot_workarea, tmp_path
) -> None:
    mock_commands.database.backup.return_value = False
    output = run_cli("uninstall", *dir_args, "-y", "--backup-file", str(tmp_path / "dump.sql")).output
    assert compare("in", "no database found, nothing to back up", output)


def test_uninstall_valid_stops_kbot(run_cli, mock_commands, dir_args, kbot_workarea) -> None:
    run_cli("uninstall", *dir_args, "-y")
    mock_commands.run_kbot_command.assert_called_once_with(kbot_workarea, "stop")


def test_uninstall_valid_continues_when_stop_fails(run_cli, mock_commands, dir_args, kbot_workarea) -> None:
    mock_commands.run_kbot_command.side_effect = RuntimeError("down")
    assert compare("in", "Warning: down", run_cli("uninstall", *dir_args, "-y").output)


def test_uninstall_valid_destroys_database(run_cli, mock_commands, dir_args, kbot_workarea) -> None:
    run_cli("uninstall", *dir_args, "-y")
    mock_commands.database.destroy.assert_called_once_with()


def test_uninstall_valid_removes_workarea(run_cli, mock_commands, dir_args, kbot_workarea) -> None:
    run_cli("uninstall", *dir_args, "-y")
    mock_commands.shutil.rmtree.assert_called_once_with(kbot_workarea)


def test_uninstall_invalid_failure_reports_error(run_cli, mock_commands, dir_args, kbot_workarea) -> None:
    mock_commands.database.destroy.side_effect = RuntimeError("boom")
    assert compare("in", "Error uninstalling workarea: boom", run_cli("uninstall", *dir_args, "-y").output)


def test_uninstall_invalid_failure_aborts(run_cli, mock_commands, dir_args, kbot_workarea) -> None:
    mock_commands.database.destroy.side_effect = RuntimeError("boom")
    assert compare("eq", run_cli("uninstall", *dir_args, "-y").exit_code, 1)


# ---------------------------------------------------------------- upgrade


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


def test_upgrade_invalid_options_are_checked(run_cli, mock_commands, dir_args, kbot_workarea) -> None:
    result = run_cli("upgrade", "-y", *dir_args)
    assert compare("in", "Options '-p/--product' and '-v/--version' are required", result.output)


def test_upgrade_invalid_requires_kbot_workarea(run_cli, mock_commands, dir_args) -> None:
    result = run_cli("upgrade", "-p", "site", "-v", "2026.01", "-y", *dir_args)
    assert compare("in", "is not a kbot workarea directory", result.output)


def test_upgrade_valid_exits_zero(run_cli, mock_commands, upgrade_args) -> None:
    assert compare("eq", run_cli(*upgrade_args).exit_code, 0)


def test_upgrade_valid_reports_success(run_cli, mock_commands, upgrade_args) -> None:
    assert compare("in", "Upgrade completed successfully.", run_cli(*upgrade_args).output)


def test_upgrade_valid_creates_upgradable(run_cli, mock_commands, upgrade_args, installer_dir) -> None:
    run_cli(*upgrade_args)
    mock_commands.InstallerUpgradable.assert_called_once_with(
        installer_path=installer_dir,
        storage_backend=StorageBackendEnum.NEXUS,
        product="site",
        version="2026.01",
        bundle=None,
        branch=None,
        provider=(),
        force=False,
        verbose=False,
    )


def test_upgrade_valid_exports_installer_dir(run_cli, mock_commands, upgrade_args, installer_dir) -> None:
    run_cli(*upgrade_args)
    assert compare("eq", os.environ["KBOT_INSTALLER"], str(installer_dir.resolve()))


def test_upgrade_valid_checks_before_changing_anything(run_cli, mock_commands, upgrade_args) -> None:
    run_cli(*upgrade_args)
    mock_commands.upgradable.check.assert_called_once_with()


def test_upgrade_invalid_check_failure_is_reported(run_cli, mock_commands, upgrade_args) -> None:
    mock_commands.upgradable.check.side_effect = UpgradeError("cancelled")
    assert compare("in", "cancelled", run_cli(*upgrade_args).output)


def test_upgrade_invalid_check_failure_aborts(run_cli, mock_commands, upgrade_args) -> None:
    mock_commands.upgradable.check.side_effect = UpgradeError("cancelled")
    assert compare("eq", run_cli(*upgrade_args).exit_code, 1)


def test_upgrade_valid_announces_target(run_cli, mock_commands, upgrade_args) -> None:
    assert compare("in", "to product site 2026.01.", run_cli(*upgrade_args).output)


def test_upgrade_valid_lists_notes(run_cli, mock_commands, upgrade_args) -> None:
    mock_commands.upgradable.notes = ["jira: kept as is"]
    assert compare("in", "  - jira: kept as is", run_cli(*upgrade_args).output)


def test_upgrade_invalid_declined_confirmation_aborts(run_cli, mock_commands, upgrade_args) -> None:
    upgrade_args.remove("-y")
    assert compare("eq", run_cli(*upgrade_args, input="n\n").exit_code, 1)


def test_upgrade_invalid_declined_confirmation_applies_nothing(run_cli, mock_commands, upgrade_args) -> None:
    upgrade_args.remove("-y")
    run_cli(*upgrade_args, input="n\n")
    mock_commands.upgradable.apply.assert_not_called()


def test_upgrade_invalid_failure_reports_error(run_cli, mock_commands, upgrade_args) -> None:
    mock_commands.upgradable.apply.side_effect = RuntimeError("boom")
    assert compare("in", "Error upgrading: boom", run_cli(*upgrade_args).output)


def test_upgrade_invalid_failure_aborts(run_cli, mock_commands, upgrade_args) -> None:
    mock_commands.upgradable.apply.side_effect = RuntimeError("boom")
    assert compare("eq", run_cli(*upgrade_args).exit_code, 1)


def test_upgrade_invalid_failure_points_to_backup(run_cli, mock_commands, upgrade_args) -> None:
    mock_commands.upgradable.apply.side_effect = RuntimeError("boom")
    assert compare("in", "The database backup is '", run_cli(*upgrade_args).output)


def test_upgrade_invalid_failure_without_backup_mentions_none(run_cli, mock_commands, upgrade_args) -> None:
    mock_commands.upgradable.apply.side_effect = RuntimeError("boom")
    assert compare("not_in", "database backup is", run_cli(*upgrade_args, "--no-backup").output)


def test_upgrade_invalid_usage_error_propagates(run_cli, mock_commands, upgrade_args) -> None:
    mock_commands.run_workarea_script.side_effect = click.UsageError("bad")
    assert compare("eq", run_cli(*upgrade_args).exit_code, 2)


def test_upgrade_invalid_abort_is_not_reported_as_error(run_cli, mock_commands, upgrade_args) -> None:
    mock_commands.run_workarea_script.side_effect = click.Abort()
    assert compare("not_in", "Error upgrading", run_cli(*upgrade_args).output)


# ---------------------------------------------------------------- _check_upgrade_options


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        pytest.param({"backup_file": "f", "no_backup": True}, "mutually exclusive", id="backup-and-no-backup"),
        pytest.param({"branch": "b"}, "requires '-v/--version'", id="branch-without-version"),
        pytest.param({"bundle": "b", "product": "p"}, "do not combine it", id="bundle-and-product"),
        pytest.param({"bundle": "b", "version": "v"}, "do not combine it", id="bundle-and-version"),
        pytest.param({}, "are required to upgrade a product installation", id="nothing"),
        pytest.param({"product": "p"}, "are required to upgrade a product installation", id="product-only"),
    ],
)
def test_checkupgradeoptions_invalid_inconsistent_options(installer_dir, kwargs, message) -> None:
    with pytest.raises(click.UsageError, match=message):
        _check_upgrade_options(
            installer_dir,
            kwargs.get("product"),
            kwargs.get("version"),
            kwargs.get("bundle"),
            kwargs.get("backup_file"),
            branch=kwargs.get("branch"),
            no_backup=kwargs.get("no_backup", False),
        )


@pytest.mark.parametrize(
    ("product", "version", "message"),
    [
        pytest.param("p", "v", "was installed from a bundle", id="product-on-bundle-install"),
        pytest.param(None, None, "Option '-v/--version' is required", id="version-missing"),
    ],
)
def test_checkupgradeoptions_invalid_bundle_install_options(bundle_installer_dir, product, version, message) -> None:
    with pytest.raises(click.UsageError, match=message):
        _check_upgrade_options(bundle_installer_dir, product, version, None, None, branch=None, no_backup=False)


@pytest.mark.parametrize(
    ("product", "version", "bundle"),
    [
        pytest.param("p", "v", None, id="product-and-version"),
        pytest.param(None, None, "b", id="bundle"),
    ],
)
def test_checkupgradeoptions_valid_consistent_options(installer_dir, product, version, bundle) -> None:
    result = _check_upgrade_options(installer_dir, product, version, bundle, None, branch=None, no_backup=False)
    assert compare("is", result, None)


def test_checkupgradeoptions_valid_bundle_install_with_version(bundle_installer_dir) -> None:
    result = _check_upgrade_options(bundle_installer_dir, None, "v", None, None, branch=None, no_backup=False)
    assert compare("is", result, None)


# ---------------------------------------------------------------- _resolve_upgrade_backup_path


def test_resolveupgradebackuppath_valid_no_backup_returns_none(installer_dir, mock_commands) -> None:
    assert compare("is", _resolve_upgrade_backup_path(installer_dir, "f.sql", no_backup=True, yes=True), None)


def test_resolveupgradebackuppath_valid_uses_given_file(installer_dir, mock_commands, tmp_path) -> None:
    result = _resolve_upgrade_backup_path(installer_dir, str(tmp_path / "f.sql"), no_backup=False, yes=False)
    assert compare("eq", result, (tmp_path / "f.sql").resolve())


def test_resolveupgradebackuppath_valid_yes_uses_default_file(installer_dir, mock_commands) -> None:
    result = _resolve_upgrade_backup_path(installer_dir, None, no_backup=False, yes=True)
    assert compare("eq", result, (installer_dir / "backup_20260102_030405.sql").resolve())


def test_resolveupgradebackuppath_valid_declined_returns_none(installer_dir, mock_commands, mocker) -> None:
    mocker.patch("cli.commands.click.confirm", autospec=True, return_value=False)
    assert compare("is", _resolve_upgrade_backup_path(installer_dir, None, no_backup=False, yes=False), None)


def test_resolveupgradebackuppath_valid_prompted_file(installer_dir, mock_commands, mocker, tmp_path) -> None:
    mocker.patch("cli.commands.click.confirm", autospec=True, return_value=True)
    mocker.patch("cli.commands.click.prompt", autospec=True, return_value=str(tmp_path / "asked.sql"))
    result = _resolve_upgrade_backup_path(installer_dir, None, no_backup=False, yes=False)
    assert compare("eq", result, (tmp_path / "asked.sql").resolve())


# ---------------------------------------------------------------- _run_upgrade


@pytest.fixture
def run_upgrade(mock_commands, installer_dir, workarea_dir):
    """Provide a function calling _run_upgrade on the test directories.

    Replaces: nothing more than mock_commands.
    Kind: fake.
    Behaviour: forwards keyword overrides (backup_path, skip_python_requirements, with_learn).
    Not exercised: the click command wrapping _run_upgrade.
    Scope: function (extends mock_commands).

    Returns:
        A callable ``(backup_path=None, *, skip_python_requirements=False, with_learn=False) -> None``.
    """

    def run(backup_path=None, *, skip_python_requirements=False, with_learn=False) -> None:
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
            with_learn=with_learn,
        )

    return run


def test_runupgrade_valid_backs_up_database(run_upgrade, mock_commands, workarea_dir, tmp_path) -> None:
    run_upgrade(tmp_path / "b.sql")
    mock_commands.run_workarea_script.assert_has_calls(
        [call(workarea_dir, "pg.sh", "start"), call(workarea_dir, "dump_db.sh", "-f", str(tmp_path / "b.sql"))]
    )


def test_runupgrade_valid_skips_backup(run_upgrade, mock_commands, workarea_dir) -> None:
    run_upgrade()
    assert compare(
        "not_in", call(workarea_dir, "dump_db.sh", "-f", "x"), mock_commands.run_workarea_script.call_args_list
    )


def test_runupgrade_valid_runs_database_scripts(run_upgrade, mock_commands, workarea_dir) -> None:
    run_upgrade()
    mock_commands.run_workarea_script.assert_has_calls(
        [
            call(workarea_dir, "pg.sh", "start"),
            call(workarea_dir, "redis.sh", "start"),
            call(workarea_dir, "upgrade_db.sh"),
            call(workarea_dir, "upgrade_patch.sh"),
        ]
    )


@pytest.mark.parametrize(
    ("with_learn", "commands"),
    [
        pytest.param(False, ["stop", "load", "restart"], id="no-learn"),
        pytest.param(True, ["stop", "load", "learn", "restart"], id="learn"),
    ],
)
def test_runupgrade_valid_runs_kbot_commands(run_upgrade, mock_commands, workarea_dir, with_learn, commands) -> None:
    run_upgrade(with_learn=with_learn)
    mock_commands.run_kbot_command.assert_has_calls([call(workarea_dir, name) for name in commands])


def test_runupgrade_valid_continues_when_stop_fails(run_upgrade, mock_commands, capsys) -> None:
    mock_commands.run_kbot_command.side_effect = [RuntimeError("down"), None, None]
    run_upgrade()
    assert compare("in", "Warning: down", capsys.readouterr().err)


@pytest.mark.parametrize(
    ("outcome", "message"),
    [
        pytest.param(UpgradeOutcome(["a", "b"], [], None), "Added products: a, b", id="added"),
        pytest.param(UpgradeOutcome([], ["c"], None), "Removed products: c", id="removed"),
        pytest.param(
            UpgradeOutcome([], [], Path("/moved")), "Removed git working copies moved to '/moved'.", id="moved"
        ),
    ],
)
def test_runupgrade_valid_reports_outcome(run_upgrade, mock_commands, capsys, outcome, message) -> None:
    mock_commands.upgradable.apply.return_value = outcome
    run_upgrade()
    assert compare("in", message, capsys.readouterr().out)


def test_runupgrade_valid_relinks_workarea(run_upgrade, mock_commands, installer_dir, workarea_dir) -> None:
    run_upgrade()
    mock_commands.WorkareaUpdatable.assert_called_once_with(
        installable=mock_commands.build_workarea.return_value, mode=UpdatableName.REPAIR
    )


def test_runupgrade_valid_builds_workarea_from_installer(
    run_upgrade, mock_commands, installer_dir, workarea_dir
) -> None:
    run_upgrade()
    mock_commands.build_workarea.assert_called_once_with(installer_path=installer_dir, workarea_path=workarea_dir)


def test_runupgrade_valid_installs_python_requirements(run_upgrade, mock_commands, installer_dir) -> None:
    run_upgrade()
    mock_commands.install_product_python_requirements.assert_called_once_with(installer_dir)


def test_runupgrade_valid_skips_python_requirements(run_upgrade, mock_commands) -> None:
    run_upgrade(skip_python_requirements=True)
    mock_commands.install_product_python_requirements.assert_not_called()


# ---------------------------------------------------------------- _rebuild_database_on_pg_major_change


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


def test_rebuilddatabase_valid_external_database_does_nothing(rebuild, mock_commands, tmp_path) -> None:
    mock_commands.resolve_pg_version.return_value = None
    rebuild(tmp_path / "b.sql")
    mock_commands.create_database.assert_not_called()


def test_rebuilddatabase_invalid_not_internal_database(rebuild, mock_commands, tmp_path, mocker) -> None:
    mock_commands.create_database.return_value = mocker.NonCallableMagicMock(spec_set=["destroy"])
    with pytest.raises(TypeError, match="Expected the internal database backend"):
        rebuild(tmp_path / "b.sql")


@pytest.mark.parametrize("data_version", [None, "16"], ids=["uninitialized", "same-major"])
def test_rebuilddatabase_valid_current_data_is_kept(rebuild, mock_commands, tmp_path, data_version) -> None:
    mock_commands.database.data_major_version.return_value = data_version
    rebuild(tmp_path / "b.sql")
    mock_commands.database.rebuild_from_backup.assert_not_called()


def test_rebuilddatabase_invalid_needs_backup(rebuild) -> None:
    with pytest.raises(RuntimeError, match="there is no backup to rebuild it from"):
        rebuild(None)


def test_rebuilddatabase_valid_rebuilds_from_backup(rebuild, mock_commands, workarea_dir, tmp_path) -> None:
    rebuild(tmp_path / "b.sql")
    mock_commands.database.rebuild_from_backup.assert_called_once_with(
        tmp_path / "b.sql", workarea_dir / "var" / "db_pg15_20260102_030405"
    )


def test_rebuilddatabase_valid_prepends_thirdparty_libraries(rebuild, mock_commands, installer_dir, tmp_path) -> None:
    rebuild(tmp_path / "b.sql")
    mock_commands.prepend_thirdparty_ld_library_path.assert_called_once_with(installer_dir)


# ---------------------------------------------------------------- private helpers


def test_resolvepgdir_valid_prefers_environment(mock_commands, installer_dir, monkeypatch) -> None:
    monkeypatch.setenv("PG_DIR", "/env-pg")
    assert compare("eq", _resolve_pg_dir(installer_dir), Path("/env-pg"))


def test_resolvepgdir_valid_falls_back_to_thirdparty(mock_commands, installer_dir) -> None:
    assert compare("eq", _resolve_pg_dir(installer_dir), Path("/pg"))


def test_resolvepgdir_invalid_missing_postgres(mock_commands, installer_dir) -> None:
    mock_commands.resolve_pg_dir_str.return_value = None
    with pytest.raises(click.UsageError, match="Unable to locate PostgreSQL"):
        _resolve_pg_dir(installer_dir)


def test_appdbsettings_valid_builds_settings() -> None:
    settings = _app_db_settings(db_host=None, db_port=1, db_user="u", db_password="p", db_name="d", pg_dir=Path("/pg"))
    expected = DbSettings(
        host="localhost", port=1, database="d", user="u", password="p", psql_path=Path("/pg/bin/psql"), schema_paths=[]
    )
    assert compare("eq", settings, expected)


def test_resolvebackuppath_valid_file_is_resolved(mock_commands, tmp_path) -> None:
    result = _resolve_backup_path(tmp_path / "dump.sql", tmp_path / "work")
    assert compare("eq", result, (tmp_path / "dump.sql").resolve())


def test_resolvebackuppath_valid_directory_gets_timestamped_file(mock_commands, tmp_path) -> None:
    result = _resolve_backup_path(tmp_path, tmp_path / "work")
    assert compare("eq", result, (tmp_path / "dump_20260102_030405.sql").resolve())


def test_resolvebackuppath_invalid_inside_workarea(mock_commands, tmp_path) -> None:
    with pytest.raises(click.UsageError, match="must be outside the workarea"):
        _resolve_backup_path(tmp_path / "work" / "dump.sql", tmp_path / "work")


def test_checkkbotworkarea_valid_with_kbot_product_dir(tmp_path) -> None:
    (tmp_path / "products" / "kbot").mkdir(parents=True)
    assert compare("is", _check_kbot_workarea(tmp_path), None)


def test_checkkbotworkarea_valid_with_products_json(kbot_workarea) -> None:
    assert compare("is", _check_kbot_workarea(kbot_workarea), None)


def test_checkkbotworkarea_invalid_not_a_workarea(tmp_path) -> None:
    with pytest.raises(click.UsageError, match="is not a kbot workarea directory"):
        _check_kbot_workarea(tmp_path)


# ---------------------------------------------------------------- restored checks (group and help)


def test_cli_valid_group_name() -> None:
    assert compare("eq", cli.name, "cli")


def test_cli_valid_group_help_mentions_installer() -> None:
    assert compare("in", "Kbot Installer", cli.help)


def test_cli_valid_has_version_option() -> None:
    assert compare("in", "version", [option.name for option in cli.params])


@pytest.mark.parametrize(
    ("command", "text"),
    [
        pytest.param("download", "Download kbot products from a product version or a bundle descriptor", id="download"),
        pytest.param("list", "List installed kbot products", id="list"),
        pytest.param("install", "Install a kbot product or bundle", id="install"),
        pytest.param("update", "Update parts of an existing kbot installation", id="update"),
    ],
)
def test_cli_valid_subcommand_help_text(run_cli, command, text) -> None:
    assert compare("in", text, run_cli(command, "--help").output)


@pytest.mark.parametrize("command", ["download", "list", "install", "update", "upgrade", "uninstall", "load"])
def test_cli_valid_short_help_equals_long_help_for_subcommand(run_cli, command) -> None:
    assert compare("eq", run_cli(command, "-h").output, run_cli(command, "--help").output)


def test_cli_valid_group_help_lists_commands(run_cli) -> None:
    assert compare("in", "download", run_cli("--help").output)


def test_cli_valid_short_help_option_is_documented(run_cli) -> None:
    assert compare("in", "-h, --help", run_cli("download", "-h").output)


# ---------------------------------------------------------------- restored checks (download)


@pytest.mark.parametrize(
    "extra",
    [
        pytest.param(["--provider", "gitlab"], id="provider"),
        pytest.param(["--storage", "minio"], id="storage"),
    ],
)
def test_download_invalid_unknown_choice_is_rejected(run_cli, mock_commands, installer_dir, extra) -> None:
    result = run_cli("download", "-i", str(installer_dir), "-p", "jira", "-v", "2025.03", *extra)
    assert compare("eq", result.exit_code, 2)


# ---------------------------------------------------------------- restored checks (install)


def test_install_invalid_license_aborts(run_cli, mock_commands, install_args) -> None:
    mock_commands.validate_license.side_effect = RuntimeError("LICENSE is expired.")
    assert compare("eq", run_cli(*install_args).exit_code, 1)


def test_install_invalid_license_is_reported(run_cli, mock_commands, install_args) -> None:
    mock_commands.validate_license.side_effect = RuntimeError("LICENSE is expired.")
    assert compare("in", "LICENSE is expired.", run_cli(*install_args).output)


def test_install_invalid_license_leaves_database_untouched(run_cli, mock_commands, install_args) -> None:
    mock_commands.validate_license.side_effect = RuntimeError("LICENSE is expired.")
    run_cli(*install_args)
    mock_commands.build_database.assert_not_called()


def test_install_invalid_license_still_installs_workarea(run_cli, mock_commands, install_args) -> None:
    mock_commands.validate_license.side_effect = RuntimeError("LICENSE is expired.")
    run_cli(*install_args)
    mock_commands.build_workarea.return_value.install.assert_called_once_with()


def test_install_valid_no_db_password_requests_random_password(run_cli, mock_commands, install_args) -> None:
    run_cli(*install_args, "--no-db-password")
    mock_commands.resolve_db_password.assert_called_once_with(None, no_password=True)


def test_install_valid_db_password_option_is_forwarded(run_cli, mock_commands, install_args) -> None:
    run_cli(*install_args, "--db-password", "secret")
    mock_commands.resolve_db_password.assert_called_once_with("secret", no_password=False)


def test_install_valid_no_admin_password_requests_random_password(run_cli, mock_commands, install_args) -> None:
    run_cli(*install_args, "--no-admin-password")
    mock_commands.resolve_admin_password.assert_called_once_with(no_password=True)


def test_install_valid_external_database_is_built_with_host(run_cli, mock_commands, install_args) -> None:
    run_cli(*install_args, "--db-host", "external-db.example.com")
    assert compare("eq", mock_commands.build_database.call_args.kwargs["db_host"], "external-db.example.com")


@pytest.mark.parametrize("flag", [[], ["--with-load"]], ids=["users-only", "with-load"])
def test_install_invalid_missing_admin_password_is_usage_error(run_cli, mock_commands, install_args, flag) -> None:
    mock_commands.resolve_admin_password.side_effect = click.UsageError("KBOT_ADMIN_PASSWORD is not set")
    assert compare("eq", run_cli(*install_args, *flag).exit_code, 2)


def test_install_invalid_missing_admin_password_is_reported(run_cli, mock_commands, install_args) -> None:
    mock_commands.resolve_admin_password.side_effect = click.UsageError("KBOT_ADMIN_PASSWORD is not set")
    assert compare("in", "KBOT_ADMIN_PASSWORD", run_cli(*install_args).output)


def test_install_invalid_missing_admin_password_downloads_nothing(run_cli, mock_commands, install_args) -> None:
    mock_commands.resolve_admin_password.side_effect = click.UsageError("KBOT_ADMIN_PASSWORD is not set")
    run_cli(*install_args)
    mock_commands.build_downloadable.assert_not_called()


def test_install_invalid_missing_admin_account_aborts(run_cli, mock_commands, install_args) -> None:
    mock_commands.set_admin_password.side_effect = RuntimeError("No 'admin' account found in the database")
    assert compare("eq", run_cli(*install_args).exit_code, 1)


def test_install_invalid_missing_admin_account_is_reported(run_cli, mock_commands, install_args) -> None:
    mock_commands.set_admin_password.side_effect = RuntimeError("No 'admin' account found in the database")
    assert compare("in", "No 'admin' account found", run_cli(*install_args).output)


def test_install_invalid_missing_admin_account_is_not_a_success(run_cli, mock_commands, install_args) -> None:
    mock_commands.set_admin_password.side_effect = RuntimeError("No 'admin' account found in the database")
    assert compare("not_in", "Installation completed successfully.", run_cli(*install_args).output)


# ---------------------------------------------------------------- restored checks (update)


def test_update_valid_how_defaults_to_interactive(run_cli, mock_commands, dir_args) -> None:
    run_cli("update", "--workarea", *dir_args)
    assert compare("eq", mock_commands.WorkareaUpdatable.call_args.kwargs["mode"], UpdatableName.INTERACTIVE)


def test_update_valid_default_how_may_prompt(run_cli, mock_commands, dir_args) -> None:
    run_cli("update", "--workarea", *dir_args)
    assert compare("is", mock_commands.build_workarea.return_value.update_mode, True)


def test_update_valid_runs_workarea_update(run_cli, mock_commands, dir_args) -> None:
    run_cli("update", "--workarea", *dir_args)
    mock_commands.WorkareaUpdatable.return_value.assert_called_once_with()


def test_update_invalid_requirements_failure_is_reported(run_cli, mock_commands, dir_args) -> None:
    mock_commands.install_product_python_requirements.side_effect = RuntimeError("Failed to install for 'acme'")
    assert compare("in", "Failed to install for 'acme'", run_cli("update", "--workarea", *dir_args).output)


def test_update_invalid_requirements_failure_aborts(run_cli, mock_commands, dir_args) -> None:
    mock_commands.install_product_python_requirements.side_effect = RuntimeError("Failed to install for 'acme'")
    assert compare("eq", run_cli("update", "--workarea", *dir_args).exit_code, 1)


def test_update_invalid_failed_products_still_install_requirements(
    run_cli, mock_commands, dir_args, installer_dir
) -> None:
    mock_commands.InstallerUpdatable.return_value.return_value = ["qakeys"]
    run_cli("update", "--installer", *dir_args)
    mock_commands.install_product_python_requirements.assert_called_once_with(installer_dir)


# ---------------------------------------------------------------- restored checks (set-admin-password)


def test_setadminpassword_invalid_missing_admin_password_is_reported(run_cli, mock_commands, installer_dir) -> None:
    mock_commands.resolve_admin_password.side_effect = click.UsageError("KBOT_ADMIN_PASSWORD is not set")
    assert compare("in", "KBOT_ADMIN_PASSWORD", run_cli("set-admin-password", "-i", str(installer_dir)).output)


def test_setadminpassword_invalid_missing_admin_password_sets_nothing(run_cli, mock_commands, installer_dir) -> None:
    mock_commands.resolve_admin_password.side_effect = click.UsageError("KBOT_ADMIN_PASSWORD is not set")
    run_cli("set-admin-password", "-i", str(installer_dir))
    mock_commands.set_admin_password.assert_not_called()


def test_setadminpassword_valid_forwards_db_options(run_cli, mock_commands, installer_dir) -> None:
    run_cli(
        "set-admin-password", "-i", str(installer_dir), "--db-host", "h", "--db-port", "6543",
        "--db-user", "u", "--db-password", "p", "--db-name", "n",
    )  # fmt: skip
    expected = DbSettings(
        host="h", port=6543, database="n", user="u", password="db-pwd", psql_path=Path("/pg/bin/psql"), schema_paths=[]
    )
    mock_commands.set_admin_password.assert_called_once_with(expected, "admin-pwd")


def test_setadminpassword_valid_resolves_given_db_password(run_cli, mock_commands, installer_dir) -> None:
    run_cli("set-admin-password", "-i", str(installer_dir), "--db-password", "p")
    mock_commands.resolve_db_password.assert_called_once_with("p", no_password=False)


# ---------------------------------------------------------------- restored checks (uninstall)


def test_uninstall_valid_backs_up_stops_then_destroys(
    run_cli, mock_commands, call_log, dir_args, kbot_workarea, tmp_path
) -> None:
    run_cli("uninstall", *dir_args, "--backup-file", str(tmp_path / "d.sql"), "-y")
    names = [entry[0] for entry in call_log.mock_calls if "(" not in entry[0]]
    assert compare("eq", names, ["backup", "kbot", "destroy"])


def test_uninstall_valid_directory_backup_gets_timestamped_file(
    run_cli, mock_commands, dir_args, kbot_workarea, tmp_path
) -> None:
    run_cli("uninstall", *dir_args, "--backup-file", str(tmp_path), "-y")
    mock_commands.database.backup.assert_called_once_with((tmp_path / "dump_20260102_030405.sql").resolve())


def test_uninstall_valid_without_backup_file_skips_dump(run_cli, mock_commands, dir_args, kbot_workarea) -> None:
    run_cli("uninstall", *dir_args, "-y")
    mock_commands.database.backup.assert_not_called()


def test_uninstall_invalid_backup_failure_is_reported(
    run_cli, mock_commands, dir_args, kbot_workarea, tmp_path
) -> None:
    mock_commands.database.backup.side_effect = RuntimeError("pg_dump failed")
    result = run_cli("uninstall", *dir_args, "--backup-file", str(tmp_path), "-y")
    assert compare("in", "Error uninstalling workarea: pg_dump failed", result.output)


def test_uninstall_invalid_backup_failure_aborts(run_cli, mock_commands, dir_args, kbot_workarea, tmp_path) -> None:
    mock_commands.database.backup.side_effect = RuntimeError("pg_dump failed")
    assert compare("eq", run_cli("uninstall", *dir_args, "--backup-file", str(tmp_path), "-y").exit_code, 1)


@pytest.mark.parametrize("untouched", ["kbot", "destroy", "rmtree"])
def test_uninstall_invalid_backup_failure_keeps_everything(
    run_cli, mock_commands, dir_args, kbot_workarea, tmp_path, untouched
) -> None:
    mock_commands.database.backup.side_effect = RuntimeError("pg_dump failed")
    run_cli("uninstall", *dir_args, "--backup-file", str(tmp_path), "-y")
    mocks = {
        "kbot": mock_commands.run_kbot_command,
        "destroy": mock_commands.database.destroy,
        "rmtree": mock_commands.shutil.rmtree,
    }
    mocks[untouched].assert_not_called()


def test_uninstall_valid_forwards_external_database_options(run_cli, mock_commands, dir_args, kbot_workarea) -> None:
    run_cli("uninstall", *dir_args, "--db-host", "db.example.com", "--db-password", "secret", "-y")
    mock_commands.resolve_db_password.assert_called_once_with("secret", no_password=False)


def test_uninstall_valid_external_host_reaches_database_factory(
    run_cli, mock_commands, dir_args, kbot_workarea
) -> None:
    run_cli("uninstall", *dir_args, "--db-host", "db.example.com", "-y")
    assert compare("eq", mock_commands.create_database.call_args.kwargs["db_host"], "db.example.com")


def test_uninstall_invalid_declined_confirmation_prompts(run_cli, mock_commands, dir_args, kbot_workarea) -> None:
    assert compare("in", "Continue with uninstallation?", run_cli("uninstall", *dir_args, input="n\n").output)


def test_uninstall_invalid_declined_confirmation_builds_no_database(
    run_cli, mock_commands, dir_args, kbot_workarea
) -> None:
    run_cli("uninstall", *dir_args, input="n\n")
    mock_commands.create_database.assert_not_called()


def test_uninstall_invalid_declined_confirmation_does_not_stop_kbot(
    run_cli, mock_commands, dir_args, kbot_workarea
) -> None:
    run_cli("uninstall", *dir_args, input="n\n")
    mock_commands.run_kbot_command.assert_not_called()


def test_uninstall_valid_confirmed_runs_uninstall(run_cli, mock_commands, dir_args, kbot_workarea) -> None:
    run_cli("uninstall", *dir_args, input="y\n")
    mock_commands.database.destroy.assert_called_once_with()


def test_uninstall_invalid_destroy_failure_keeps_workarea(run_cli, mock_commands, dir_args, kbot_workarea) -> None:
    mock_commands.database.destroy.side_effect = RuntimeError("still running")
    run_cli("uninstall", *dir_args, "-y")
    mock_commands.shutil.rmtree.assert_not_called()


def test_uninstall_valid_workarea_without_products_dir_is_accepted(
    run_cli, mock_commands, dir_args, kbot_workarea
) -> None:
    assert compare("eq", run_cli("uninstall", *dir_args, "-y").exit_code, 0)


# ---------------------------------------------------------------- restored checks (upgrade)


def test_upgrade_valid_runs_steps_in_order(run_cli, mock_commands, call_log, upgrade_args) -> None:
    run_cli(*upgrade_args)
    names = [entry[0] for entry in call_log.mock_calls if "(" not in entry[0]]
    assert compare(
        "eq",
        names,
        [
            "scripts",
            "scripts",
            "kbot",
            "apply",
            "relink",
            "requirements",
            "scripts",
            "scripts",
            "scripts",
            "scripts",
            "kbot",
            "kbot",
        ],
    )


def test_upgrade_valid_dumps_into_default_backup_file(
    run_cli, mock_commands, upgrade_args, installer_dir, workarea_dir
) -> None:
    run_cli(*upgrade_args)
    mock_commands.run_workarea_script.assert_any_call(
        workarea_dir, "dump_db.sh", "-f", str((installer_dir / "backup_20260102_030405.sql").resolve())
    )


def test_upgrade_valid_uses_repair_strategy(run_cli, mock_commands, upgrade_args) -> None:
    run_cli(*upgrade_args)
    assert compare("eq", mock_commands.WorkareaUpdatable.call_args.kwargs["mode"], UpdatableName.REPAIR)


def test_upgrade_valid_learns_after_load(run_cli, mock_commands, upgrade_args, workarea_dir) -> None:
    run_cli(*upgrade_args, "--no-backup", "--with-learn")
    mock_commands.run_kbot_command.assert_has_calls(
        [call(workarea_dir, "load"), call(workarea_dir, "learn"), call(workarea_dir, "restart")]
    )


@pytest.mark.parametrize("mock_name", ["run_workarea_script", "run_kbot_command"])
def test_upgrade_invalid_check_failure_changes_nothing(run_cli, mock_commands, upgrade_args, mock_name) -> None:
    mock_commands.upgradable.check.side_effect = UpgradeError("Installer is not ready: demo dirty")
    run_cli(*upgrade_args)
    getattr(mock_commands, mock_name).assert_not_called()


def test_upgrade_invalid_check_failure_message_is_shown(run_cli, mock_commands, upgrade_args) -> None:
    mock_commands.upgradable.check.side_effect = UpgradeError("Installer is not ready: demo dirty")
    assert compare("in", "Installer is not ready: demo dirty", run_cli(*upgrade_args).output)


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        pytest.param(
            ["-b", "ev-basic-2026.01.0003", "-v", "2026.01"],
            "'-b/--bundle' names the exact bundle",
            id="bundle-version",
        ),
        pytest.param(
            ["-p", "site", "-v", "2026.01", "--backup-file", "x.sql", "--no-backup"],
            "mutually exclusive",
            id="backup-options",
        ),
        pytest.param(["-p", "site"], "Options '-p/--product' and '-v/--version' are required", id="no-version"),
        pytest.param(["-p", "site", "-B", "KB-1"], "Option '-B/--branch' requires '-v/--version'.", id="branch"),
        pytest.param(
            ["-b", "ev-basic-2026.01.0003", "-B", "KB-1"],
            "Option '-B/--branch' requires '-v/--version'.",
            id="bundle-branch",
        ),
    ],
)
def test_upgrade_invalid_inconsistent_options_are_usage_errors(
    run_cli, mock_commands, kbot_workarea, dir_args, extra, message
) -> None:
    result = run_cli("upgrade", *extra, "-y", *dir_args)
    assert compare("eq", (result.exit_code, message in result.output), (2, True))


def test_upgrade_invalid_inconsistent_options_build_nothing(run_cli, mock_commands, kbot_workarea, dir_args) -> None:
    run_cli("upgrade", "-p", "site", "-B", "KB-1", "-y", *dir_args)
    mock_commands.InstallerUpgradable.assert_not_called()


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        pytest.param(["-p", "site", "-v", "2026.01"], "was installed from a bundle", id="product-on-bundle"),
        pytest.param([], "Option '-v/--version' is required.", id="version-missing"),
    ],
)
def test_upgrade_invalid_bundle_install_options_are_usage_errors(
    run_cli, mock_commands, kbot_workarea, bundle_installer_dir, workarea_dir, extra, message
) -> None:
    result = run_cli("upgrade", *extra, "-y", "-i", str(bundle_installer_dir), "-w", str(workarea_dir))
    assert compare("eq", (result.exit_code, message in result.output), (2, True))


def test_upgrade_valid_interactive_backup_uses_default_file(
    run_cli, mock_commands, upgrade_args, installer_dir, workarea_dir
) -> None:
    upgrade_args.remove("-y")
    run_cli(*upgrade_args, input="y\ny\n\n")
    mock_commands.run_workarea_script.assert_any_call(
        workarea_dir, "dump_db.sh", "-f", str((installer_dir / "backup_20260102_030405.sql").resolve())
    )


def test_upgrade_valid_declined_backup_skips_dump(
    run_cli, mock_commands, upgrade_args, installer_dir, workarea_dir
) -> None:
    upgrade_args.remove("-y")
    run_cli(*upgrade_args, input="y\nn\n")
    assert compare(
        "not_in",
        call(workarea_dir, "dump_db.sh", "-f", str((installer_dir / "backup_20260102_030405.sql").resolve())),
        mock_commands.run_workarea_script.call_args_list,
    )


def test_upgrade_invalid_script_failure_points_at_given_backup(run_cli, mock_commands, upgrade_args, tmp_path) -> None:
    mock_commands.run_workarea_script.side_effect = [
        None,
        None,
        None,
        None,
        RuntimeError("'upgrade_db.sh' failed (exit 1)."),
    ]
    output = run_cli(*upgrade_args, "--backup-file", str(tmp_path / "kbot.sql")).output
    assert compare("in", f"The database backup is '{(tmp_path / 'kbot.sql').resolve()}'", output)


def test_upgrade_invalid_script_failure_message_is_shown(run_cli, mock_commands, upgrade_args, tmp_path) -> None:
    mock_commands.run_workarea_script.side_effect = [
        None,
        None,
        None,
        None,
        RuntimeError("'upgrade_db.sh' failed (exit 1)."),
    ]
    assert compare("in", "Error upgrading: 'upgrade_db.sh' failed (exit 1).", run_cli(*upgrade_args).output)


def test_upgrade_invalid_script_failure_does_not_restart_kbot(
    run_cli, mock_commands, upgrade_args, workarea_dir
) -> None:
    mock_commands.run_workarea_script.side_effect = [
        None,
        None,
        None,
        None,
        RuntimeError("'upgrade_db.sh' failed (exit 1)."),
    ]
    run_cli(*upgrade_args)
    assert compare("not_in", call(workarea_dir, "restart"), mock_commands.run_kbot_command.call_args_list)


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


def test_upgrade_valid_pg_major_change_rebuilds_before_database_scripts(
    run_cli, pg_major_change, call_log, upgrade_args
) -> None:
    run_cli(*upgrade_args)
    names = [entry[0] for entry in call_log.mock_calls if "(" not in entry[0]]
    assert compare("eq", names[names.index("requirements") + 1], "rebuild")


def test_upgrade_valid_pg_major_change_rebuilds_from_backup(
    run_cli, pg_major_change, upgrade_args, installer_dir, workarea_dir
) -> None:
    run_cli(*upgrade_args)
    pg_major_change.database.rebuild_from_backup.assert_called_once_with(
        (installer_dir / "backup_20260102_030405.sql").resolve(), workarea_dir / "var" / "db_pg11_20260102_030405"
    )


def test_upgrade_valid_pg_major_change_is_announced(run_cli, pg_major_change, upgrade_args) -> None:
    assert compare("in", "PostgreSQL 11 -> 16.10: rebuilding the database", run_cli(*upgrade_args).output)


@pytest.mark.parametrize(("shipped", "data"), [("16", "16"), ("9.6", "9.6")])
def test_upgrade_valid_same_pg_major_keeps_database(run_cli, pg_major_change, upgrade_args, shipped, data) -> None:
    pg_major_change.major_version.return_value = shipped
    pg_major_change.database.data_major_version.return_value = data
    run_cli(*upgrade_args)
    pg_major_change.database.rebuild_from_backup.assert_not_called()


def test_upgrade_invalid_pg_major_change_without_backup_is_reported(run_cli, pg_major_change, upgrade_args) -> None:
    output = run_cli(*upgrade_args, "--no-backup").output
    assert compare("in", "created by PostgreSQL 11, which PostgreSQL 16.10 cannot start", output)


def test_upgrade_invalid_pg_major_change_without_backup_aborts(run_cli, pg_major_change, upgrade_args) -> None:
    assert compare("eq", run_cli(*upgrade_args, "--no-backup").exit_code, 1)


def test_upgrade_invalid_pg_major_change_without_backup_rebuilds_nothing(
    run_cli, pg_major_change, upgrade_args
) -> None:
    run_cli(*upgrade_args, "--no-backup")
    pg_major_change.database.rebuild_from_backup.assert_not_called()


def test_upgrade_invalid_pg_major_change_without_backup_skips_database_scripts(
    run_cli, pg_major_change, upgrade_args, workarea_dir
) -> None:
    run_cli(*upgrade_args, "--no-backup")
    assert compare("not_in", call(workarea_dir, "upgrade_db.sh"), pg_major_change.run_workarea_script.call_args_list)
