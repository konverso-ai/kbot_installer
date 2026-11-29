"""Tests for database.internal_database module."""

import contextlib

import pytest

from database import postgres_cluster
from database.internal_database import InternalDatabase
from utils.utils_for_unit_tests import compare


@pytest.fixture
def mock_prepare_steps(mocker, mock_cluster):
    """Patch the role and database creation steps run by InternalDatabase.prepare.

    Replaces: InternalDatabase._create_role_if_missing, InternalDatabase._create_database_if_missing.
    Kind: mock.
    Behaviour: both do nothing; exposed as ``.role`` and ``.database``.
    Not exercised: role/database creation SQL.
    Scope: function (call counts must not leak between tests).
    """
    return type(
        "Steps",
        (),
        {
            "role": mocker.patch.object(InternalDatabase, "_create_role_if_missing", autospec=True),
            "database": mocker.patch.object(InternalDatabase, "_create_database_if_missing", autospec=True),
        },
    )


@pytest.fixture
def old_cluster(internal_settings):
    """Create a PostgreSQL 11 data directory and return where it is moved on rebuild.

    Replaces: nothing (writes under ``tmp_path``).
    Kind: fake.
    Behaviour: ``pg_data/PG_VERSION`` contains ``11``; returns the not yet existing ``data_pg11`` path.
    Not exercised: real cluster contents.
    Scope: function (files live under the per-test ``tmp_path``).
    """
    internal_settings.pg_data.mkdir(parents=True)
    (internal_settings.pg_data / "PG_VERSION").write_text("11\n")
    return internal_settings.pg_data.with_name("data_pg11")


def test_prepare_valid_ensures_cluster_is_running(mock_prepare_steps, mock_cluster, internal_db, internal_settings) -> None:
    """Test prepare starts the cluster when needed."""
    internal_db.prepare()

    mock_cluster.ensure_running.assert_called_once_with(internal_settings)


def test_prepare_valid_creates_role(mock_prepare_steps, internal_db) -> None:
    """Test prepare creates the application role."""
    internal_db.prepare()

    mock_prepare_steps.role.assert_called_once_with(internal_db)


def test_prepare_valid_creates_database(mock_prepare_steps, internal_db) -> None:
    """Test prepare creates the application database."""
    internal_db.prepare()

    mock_prepare_steps.database.assert_called_once_with(internal_db)


def test_check_connection_valid_connects_with_settings(mock_internal_utils, internal_db, internal_settings) -> None:
    """Test check_connection opens a connection with the settings."""
    internal_db.check_connection()

    mock_internal_utils.connect.assert_called_once_with(internal_settings)


def test_check_connection_valid_closes_connection(mock_internal_utils, internal_db) -> None:
    """Test check_connection leaves the connection context."""
    internal_db.check_connection()

    mock_internal_utils.connect.return_value.__exit__.assert_called_once()


def test_initialize_valid_applies_schema_when_empty(mock_internal_utils, internal_db, internal_settings) -> None:
    """Test initialize applies the schema to an empty database."""
    mock_internal_utils.is_database_empty.return_value = True

    internal_db.initialize()

    mock_internal_utils.apply_schema.assert_called_once_with(internal_settings)


def test_initialize_valid_skips_schema_when_not_empty(mock_internal_utils, internal_db) -> None:
    """Test initialize leaves a populated database untouched."""
    internal_db.initialize()

    mock_internal_utils.apply_schema.assert_not_called()


def test_upgrade_valid_applies_upgrades_when_not_empty(mock_internal_utils, internal_db, internal_settings) -> None:
    """Test upgrade applies missing upgrades to a populated database."""
    internal_db.upgrade()

    mock_internal_utils.apply_missing_upgrades.assert_called_once_with(internal_settings)


def test_upgrade_valid_skips_upgrades_when_empty(mock_internal_utils, internal_db) -> None:
    """Test upgrade applies nothing to an empty database."""
    mock_internal_utils.is_database_empty.return_value = True

    internal_db.upgrade()

    mock_internal_utils.apply_missing_upgrades.assert_not_called()


def test_backup_valid_dumps_running_server(
    mock_cluster, mock_internal_utils, internal_db, internal_settings, tmp_path
) -> None:
    """Test backup dumps the database into the given file."""
    internal_db.backup(tmp_path / "dump.sql")

    mock_internal_utils.dump_database.assert_called_once_with(internal_settings, tmp_path / "dump.sql")


def test_backup_valid_returns_true_when_dumped(mock_cluster, mock_internal_utils, internal_db, tmp_path) -> None:
    """Test backup reports a dump was made."""
    assert compare("is", internal_db.backup(tmp_path / "dump.sql"), True)  # noqa: FBT003


def test_backup_valid_does_not_start_running_server(
    mock_cluster, mock_internal_utils, internal_db, tmp_path
) -> None:
    """Test backup leaves a running server alone."""
    internal_db.backup(tmp_path / "dump.sql")

    mock_cluster.start.assert_not_called()


def test_backup_valid_starts_stopped_server(
    mock_cluster, mock_internal_utils, internal_db, internal_settings, tmp_path
) -> None:
    """Test backup starts a stopped server before dumping."""
    mock_cluster.is_running.return_value = False

    internal_db.backup(tmp_path / "dump.sql")

    mock_cluster.start.assert_called_once_with(internal_settings)


def test_backup_valid_returns_false_without_cluster(
    mock_cluster, mock_internal_utils, internal_db, tmp_path
) -> None:
    """Test backup reports nothing to back up when the cluster was never initialized."""
    mock_cluster.is_initialized.return_value = False

    assert compare("is", internal_db.backup(tmp_path / "dump.sql"), False)  # noqa: FBT003


def test_backup_valid_does_not_dump_without_cluster(
    mock_cluster, mock_internal_utils, internal_db, tmp_path
) -> None:
    """Test backup dumps nothing when the cluster was never initialized."""
    mock_cluster.is_initialized.return_value = False

    internal_db.backup(tmp_path / "dump.sql")

    mock_internal_utils.dump_database.assert_not_called()


def test_destroy_valid_stops_running_server(mock_cluster, internal_db, internal_settings) -> None:
    """Test destroy stops a running server."""
    mock_cluster.is_running.side_effect = [True, False]

    internal_db.destroy()

    mock_cluster.stop.assert_called_once_with(internal_settings)


@pytest.mark.parametrize(
    ("initialized", "running"),
    [
        pytest.param(True, False, id="idle-cluster"),
        pytest.param(False, False, id="no-cluster"),
    ],
)
def test_destroy_valid_does_not_stop_idle_or_missing_cluster(
    mock_cluster, internal_db, initialized, running
) -> None:
    """Test destroy does not stop a server that is not running."""
    mock_cluster.is_initialized.return_value = initialized
    mock_cluster.is_running.return_value = running

    internal_db.destroy()

    mock_cluster.stop.assert_not_called()


def test_destroy_valid_deletes_data_directory(mock_cluster, internal_db, internal_settings) -> None:
    """Test destroy deletes the data directory once the server is stopped."""
    internal_settings.pg_data.mkdir(parents=True)
    mock_cluster.is_running.side_effect = [True, False]

    internal_db.destroy()

    assert compare("is", internal_settings.pg_data.exists(), False)  # noqa: FBT003


def test_destroy_invalid_raises_when_server_does_not_stop(mock_cluster, internal_db, internal_settings) -> None:
    """Test destroy raises when the server is still running after stop."""
    internal_settings.pg_data.mkdir(parents=True)

    with pytest.raises(postgres_cluster.PostgresClusterError, match="still running"):
        internal_db.destroy()


def test_destroy_invalid_keeps_data_when_server_does_not_stop(mock_cluster, internal_db, internal_settings) -> None:
    """Test destroy keeps the data directory when the server is still running."""
    internal_settings.pg_data.mkdir(parents=True)

    with contextlib.suppress(postgres_cluster.PostgresClusterError):
        internal_db.destroy()

    assert compare("is", internal_settings.pg_data.exists(), True)  # noqa: FBT003


def test_data_major_version_valid_returns_cluster_version(mock_cluster, internal_db) -> None:
    """Test data_major_version returns the version read from the data directory."""
    mock_cluster.data_major_version.return_value = "11"

    assert compare("eq", internal_db.data_major_version(), "11")


def test_data_major_version_valid_passes_settings(mock_cluster, internal_db, internal_settings) -> None:
    """Test data_major_version asks the cluster module about its own settings."""
    internal_db.data_major_version()

    mock_cluster.data_major_version.assert_called_once_with(internal_settings)


def test_rebuild_from_backup_valid_moves_data_before_prepare(
    mock_cluster, mock_internal_utils, mock_prepare, internal_db, internal_settings, old_cluster, tmp_path
) -> None:
    """Test the old data directory is moved away before the new cluster is prepared."""
    mock_cluster.is_running.return_value = False
    seen = []
    mock_prepare.side_effect = lambda _self: seen.append(not internal_settings.pg_data.exists())

    internal_db.rebuild_from_backup(tmp_path / "backup.sql", old_cluster)

    assert compare("eq", seen, [True])


def test_rebuild_from_backup_valid_keeps_previous_data(
    mock_cluster, mock_internal_utils, mock_prepare, internal_db, old_cluster, tmp_path
) -> None:
    """Test the old data directory is kept at the given location."""
    mock_cluster.is_running.return_value = False

    internal_db.rebuild_from_backup(tmp_path / "backup.sql", old_cluster)

    assert compare("is", (old_cluster / "PG_VERSION").is_file(), True)  # noqa: FBT003


def test_rebuild_from_backup_valid_drops_owned_objects(
    mock_cluster, mock_internal_utils, mock_prepare, internal_db, internal_settings, old_cluster, tmp_path
) -> None:
    """Test the objects created by the new cluster are dropped before the load."""
    mock_cluster.is_running.return_value = False

    internal_db.rebuild_from_backup(tmp_path / "backup.sql", old_cluster)

    mock_internal_utils.drop_owned_objects.assert_called_once_with(internal_settings)


def test_rebuild_from_backup_valid_loads_backup(
    mock_cluster, mock_internal_utils, mock_prepare, internal_db, internal_settings, old_cluster, tmp_path
) -> None:
    """Test the backup file is executed against the new database."""
    mock_cluster.is_running.return_value = False

    internal_db.rebuild_from_backup(tmp_path / "backup.sql", old_cluster)

    mock_internal_utils.execute_sql_file.assert_called_once_with(internal_settings, tmp_path / "backup.sql")


def test_rebuild_from_backup_valid_stops_server_at_the_end(
    mock_cluster, mock_internal_utils, mock_prepare, internal_db, internal_settings, old_cluster, tmp_path
) -> None:
    """Test the server is stopped after a successful rebuild."""
    mock_cluster.is_running.return_value = False

    internal_db.rebuild_from_backup(tmp_path / "backup.sql", old_cluster)

    mock_cluster.stop.assert_called_once_with(internal_settings)


def test_rebuild_from_backup_valid_runs_steps_in_order(
    mock_cluster, mock_internal_utils, mock_prepare, internal_db, old_cluster, tmp_path
) -> None:
    """Test prepare, drop, load and stop run in this order."""
    mock_cluster.is_running.return_value = False
    order = []
    mock_prepare.side_effect = lambda _self: order.append("prepare")
    mock_internal_utils.drop_owned_objects.side_effect = lambda _settings: order.append("drop")
    mock_internal_utils.execute_sql_file.side_effect = lambda _settings, _path: order.append("load")
    mock_cluster.stop.side_effect = lambda _settings: order.append("stop")

    internal_db.rebuild_from_backup(tmp_path / "backup.sql", old_cluster)

    assert compare("eq", order, ["prepare", "drop", "load", "stop"])


def test_rebuild_from_backup_invalid_propagates_load_failure(
    mock_cluster, mock_internal_utils, mock_prepare, internal_db, old_cluster, tmp_path
) -> None:
    """Test a failing load raises its error."""
    mock_cluster.is_running.return_value = False
    mock_internal_utils.execute_sql_file.side_effect = RuntimeError("bad dump")

    with pytest.raises(RuntimeError, match="bad dump"):
        internal_db.rebuild_from_backup(tmp_path / "backup.sql", old_cluster)


def test_rebuild_from_backup_invalid_stops_new_server_when_load_fails(
    mock_cluster, mock_internal_utils, mock_prepare, internal_db, old_cluster, tmp_path
) -> None:
    """Test the new server is stopped even when the load fails."""
    mock_cluster.is_running.return_value = False
    mock_internal_utils.execute_sql_file.side_effect = RuntimeError("bad dump")

    with contextlib.suppress(RuntimeError):
        internal_db.rebuild_from_backup(tmp_path / "backup.sql", old_cluster)

    mock_cluster.stop.assert_called_once()


def test_rebuild_from_backup_invalid_refuses_running_server(
    mock_cluster, mock_prepare, internal_db, old_cluster, tmp_path
) -> None:
    """Test a running server of the current data directory raises PostgresClusterError."""
    with pytest.raises(postgres_cluster.PostgresClusterError, match="still running"):
        internal_db.rebuild_from_backup(tmp_path / "backup.sql", old_cluster)


def test_rebuild_from_backup_invalid_does_not_prepare_when_server_running(
    mock_cluster, mock_prepare, internal_db, old_cluster, tmp_path
) -> None:
    """Test nothing is rebuilt when the server is running."""
    with contextlib.suppress(postgres_cluster.PostgresClusterError):
        internal_db.rebuild_from_backup(tmp_path / "backup.sql", old_cluster)

    mock_prepare.assert_not_called()


def test_rebuild_from_backup_invalid_refuses_existing_destination(
    mock_cluster, mock_prepare, internal_db, old_cluster, tmp_path
) -> None:
    """Test an existing destination raises FileExistsError."""
    mock_cluster.is_running.return_value = False
    old_cluster.mkdir()

    with pytest.raises(FileExistsError):
        internal_db.rebuild_from_backup(tmp_path / "backup.sql", old_cluster)


def test_rebuild_from_backup_invalid_keeps_current_data_when_destination_exists(
    mock_cluster, mock_prepare, internal_db, internal_settings, old_cluster, tmp_path
) -> None:
    """Test the current data directory stays in place when the destination exists."""
    mock_cluster.is_running.return_value = False
    old_cluster.mkdir()

    with contextlib.suppress(FileExistsError):
        internal_db.rebuild_from_backup(tmp_path / "backup.sql", old_cluster)

    assert compare("is", (internal_settings.pg_data / "PG_VERSION").is_file(), True)  # noqa: FBT003


@pytest.mark.parametrize(
    ("kwargs", "dbname"),
    [
        pytest.param({}, "postgres", id="admin-database"),
        pytest.param({"database": "other"}, "other", id="given-database"),
    ],
)
def test_admin_connect_valid_connects_with_admin_credentials(
    mock_psycopg_connect, internal_db, internal_settings, kwargs, dbname
) -> None:
    """Test the admin connection uses the admin credentials and the requested database."""
    internal_db._admin_connect(**kwargs)  # noqa: SLF001

    mock_psycopg_connect.assert_called_once_with(
        host=internal_settings.host,
        port=internal_settings.port,
        dbname=dbname,
        user=internal_settings.admin_user,
        password=internal_settings.admin_password,
    )


def test_admin_connect_valid_enables_autocommit(mock_psycopg_connect, internal_db) -> None:
    """Test the admin connection is autocommit."""
    connection = internal_db._admin_connect()  # noqa: SLF001

    assert compare("is", connection.autocommit, True)  # noqa: FBT003


def test_admin_connect_valid_returns_connection(mock_psycopg_connect, internal_db) -> None:
    """Test the admin connection is the one opened by psycopg."""
    assert compare("is", internal_db._admin_connect(), mock_psycopg_connect.return_value)  # noqa: SLF001


def test_create_role_if_missing_valid_looks_up_role(mock_admin_cursor, internal_db, internal_settings) -> None:
    """Test the role lookup is parameterized by the user name."""
    mock_admin_cursor.fetchone.return_value = (1,)

    internal_db._create_role_if_missing()  # noqa: SLF001

    mock_admin_cursor.execute.assert_called_once_with(
        "SELECT 1 FROM pg_roles WHERE rolname = %s", (internal_settings.user,)
    )


def test_create_role_if_missing_valid_creates_role_when_missing(mock_admin_cursor, internal_db) -> None:
    """Test a missing role is created with a second statement."""
    mock_admin_cursor.fetchone.return_value = None

    internal_db._create_role_if_missing()  # noqa: SLF001

    assert compare("eq", mock_admin_cursor.execute.call_count, 2)


@pytest.mark.parametrize("expected", ["user", "password"])
def test_create_role_if_missing_valid_create_statement_contains(mock_admin_cursor, internal_db, expected) -> None:
    """Test the CREATE ROLE statement carries the role name and password."""
    mock_admin_cursor.fetchone.return_value = None

    internal_db._create_role_if_missing()  # noqa: SLF001

    assert compare("in", expected, str(mock_admin_cursor.execute.call_args_list[1].args[0]))


def test_create_database_if_missing_valid_uses_admin_connection(
    mock_admin_connect, mock_admin_cursor, internal_db
) -> None:
    """Test the lookup runs on the default admin connection."""
    mock_admin_cursor.fetchone.return_value = (1,)

    internal_db._create_database_if_missing()  # noqa: SLF001

    mock_admin_connect.assert_called_once_with(internal_db)


def test_create_database_if_missing_valid_skips_creation_when_exists(
    mock_admin_cursor, mock_configure_new_database, internal_db
) -> None:
    """Test an existing database is not created again."""
    mock_admin_cursor.fetchone.return_value = (1,)

    internal_db._create_database_if_missing()  # noqa: SLF001

    assert compare("eq", mock_admin_cursor.execute.call_count, 1)


def test_create_database_if_missing_valid_skips_configuration_when_exists(
    mock_admin_cursor, mock_configure_new_database, internal_db
) -> None:
    """Test an existing database is not reconfigured."""
    mock_admin_cursor.fetchone.return_value = (1,)

    internal_db._create_database_if_missing()  # noqa: SLF001

    mock_configure_new_database.assert_not_called()


def test_create_database_if_missing_valid_creates_database_when_missing(
    mock_admin_cursor, mock_configure_new_database, internal_db
) -> None:
    """Test a missing database is created with a second statement."""
    mock_admin_cursor.fetchone.return_value = None

    internal_db._create_database_if_missing()  # noqa: SLF001

    assert compare("eq", mock_admin_cursor.execute.call_count, 2)


@pytest.mark.parametrize("expected", ["db", "template0", "user"])
def test_create_database_if_missing_valid_create_statement_contains(
    mock_admin_cursor, mock_configure_new_database, internal_db, expected
) -> None:
    """Test the CREATE DATABASE statement carries the database, template and owner."""
    mock_admin_cursor.fetchone.return_value = None

    internal_db._create_database_if_missing()  # noqa: SLF001

    assert compare("in", expected, str(mock_admin_cursor.execute.call_args_list[1].args[0]))


def test_create_database_if_missing_valid_configures_new_database(
    mock_admin_cursor, mock_configure_new_database, internal_db
) -> None:
    """Test a created database is configured."""
    mock_admin_cursor.fetchone.return_value = None

    internal_db._create_database_if_missing()  # noqa: SLF001

    mock_configure_new_database.assert_called_once_with(internal_db)


def test_configure_new_database_valid_connects_to_application_database(
    mock_admin_connect, mock_admin_cursor, internal_db, internal_settings
) -> None:
    """Test the configuration runs on the application database."""
    internal_db._configure_new_database()  # noqa: SLF001

    mock_admin_connect.assert_called_once_with(internal_db, database=internal_settings.database)


def test_configure_new_database_valid_sets_schema_owner_only_by_default(mock_admin_cursor, internal_db) -> None:
    """Test only the schema owner is changed without max_connections."""
    internal_db._configure_new_database()  # noqa: SLF001

    assert compare("eq", mock_admin_cursor.execute.call_count, 1)


def test_configure_new_database_valid_schema_owner_is_application_user(mock_admin_cursor, internal_db) -> None:
    """Test the public schema is given to the application role."""
    internal_db._configure_new_database()  # noqa: SLF001

    assert compare("in", "user", str(mock_admin_cursor.execute.call_args_list[0].args[0]))


@pytest.mark.parametrize("expected", ["max_connections", "512"])
def test_configure_new_database_valid_sets_max_connections_when_configured(
    mock_admin_cursor, make_internal_settings, expected
) -> None:
    """Test a configured max_connections is applied with a second statement."""
    InternalDatabase(make_internal_settings(max_connections=512))._configure_new_database()  # noqa: SLF001

    assert compare("in", expected, str(mock_admin_cursor.execute.call_args_list[1].args[0]))
