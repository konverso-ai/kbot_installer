"""Shared fixtures for the database package unit tests."""

from collections.abc import Callable
from pathlib import Path
from subprocess import CompletedProcess
from types import SimpleNamespace
from unittest.mock import create_autospec

import pytest
from pytest_mock import MockerFixture

from database.base import DatabaseBackend, DbSettings, ExternalDbSettings, InternalDbSettings
from database.external_database import ExternalDatabase
from database.internal_database import InternalDatabase

# --- settings data (database.base) ---


@pytest.fixture
def make_db_kwargs(tmp_path: Path) -> Callable[..., dict]:
    """Build the keyword arguments of a valid ``DbSettings``.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``make_db_kwargs(without=(), **overrides)`` returns database/user/password, a psql path and one schema path under ``tmp_path``, minus ``without``, plus ``overrides``.
    Not exercised: validation of the omitted fields.
    Scope: function (paths live under the per-test ``tmp_path``).
    """

    def make(without: tuple[str, ...] = (), **overrides: object) -> dict:
        kwargs = {
            "database": "db",
            "user": "user",
            "password": "password",
            "psql_path": tmp_path / "pg" / "bin" / "psql",
            "schema_paths": [tmp_path / "schema.sql"],
            **overrides,
        }
        return {key: value for key, value in kwargs.items() if key not in without}

    return make


@pytest.fixture
def make_internal_kwargs(tmp_path: Path, make_db_kwargs: Callable[..., dict]) -> Callable[..., dict]:
    """Build the keyword arguments of a valid ``InternalDbSettings``.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``make_internal_kwargs(without=(), **overrides)`` returns the ``make_db_kwargs`` fields plus admin password and cluster paths under ``tmp_path``.
    Not exercised: validation of the omitted fields.
    Scope: function (paths live under the per-test ``tmp_path``).
    """

    def make(without: tuple[str, ...] = (), **overrides: object) -> dict:
        kwargs = {
            **make_db_kwargs(),
            "admin_password": "admin",
            "pg_dir": tmp_path / "pg",
            "pg_data": tmp_path / "pg" / "data",
            "log_path": tmp_path / "pg" / "logs" / "postgres.log",
            **overrides,
        }
        return {key: value for key, value in kwargs.items() if key not in without}

    return make


@pytest.fixture
def make_internal_settings(make_internal_kwargs: Callable[..., dict]) -> Callable[..., InternalDbSettings]:
    """Build ``InternalDbSettings`` with overridable fields.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``make_internal_settings(**overrides)`` validates ``make_internal_kwargs(**overrides)``.
    Not exercised: nothing.
    Scope: function (paths live under the per-test ``tmp_path``).
    """
    return lambda **overrides: InternalDbSettings(**make_internal_kwargs(**overrides))


@pytest.fixture
def make_external_settings(make_db_kwargs: Callable[..., dict]) -> Callable[..., ExternalDbSettings]:
    """Build ``ExternalDbSettings`` with overridable fields.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``make_external_settings(**overrides)`` validates ``make_db_kwargs(**overrides)``.
    Not exercised: nothing.
    Scope: function (paths live under the per-test ``tmp_path``).
    """
    return lambda **overrides: ExternalDbSettings(**make_db_kwargs(**overrides))


@pytest.fixture
def db_settings(make_db_kwargs: Callable[..., dict]) -> DbSettings:
    """Provide valid common database settings.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``DbSettings(**make_db_kwargs())``.
    Not exercised: nothing.
    Scope: function (paths live under the per-test ``tmp_path``).
    """
    return DbSettings(**make_db_kwargs())


@pytest.fixture
def internal_settings(make_internal_settings: Callable[..., InternalDbSettings]) -> InternalDbSettings:
    """Provide valid internal database settings.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``make_internal_settings()``.
    Not exercised: nothing.
    Scope: function (paths live under the per-test ``tmp_path``).
    """
    return make_internal_settings()


@pytest.fixture
def external_settings(make_external_settings: Callable[..., ExternalDbSettings]) -> ExternalDbSettings:
    """Provide valid external database settings (schema creation disabled).

    Replaces: nothing.
    Kind: data.
    Behaviour: ``make_external_settings()``.
    Not exercised: nothing.
    Scope: function (paths live under the per-test ``tmp_path``).
    """
    return make_external_settings()


# --- utils ---


@pytest.fixture
def mock_utils_connect(mocker: MockerFixture):
    """Patch the psycopg connect function used by database.utils.

    Replaces: database.utils.psycopg.connect.
    Kind: mock.
    Behaviour: returns a context-manager connection.
    Not exercised: real PostgreSQL connection.
    Scope: function (call counts must not leak between tests).
    """
    return mocker.patch("database.utils.psycopg.connect", autospec=True)


@pytest.fixture
def mock_utils_conn(mock_utils_connect):
    """Provide the connection yielded by ``with connect(...) as conn`` in database.utils.

    Replaces: nothing (configures ``mock_utils_connect``).
    Kind: mock.
    Behaviour: the connection exposes ``cursor()`` as a context manager.
    Not exercised: real transactions.
    Scope: function (call counts must not leak between tests).
    """
    return mock_utils_connect.return_value.__enter__.return_value


@pytest.fixture
def mock_utils_cursor(mock_utils_conn):
    """Provide the cursor yielded by ``conn.cursor()`` in database.utils.

    Replaces: nothing (configures ``mock_utils_conn``).
    Kind: mock.
    Behaviour: ``execute``/``fetchone``/``fetchall`` return MagicMocks until configured by the test.
    Not exercised: real SQL execution.
    Scope: function (call counts must not leak between tests).
    """
    return mock_utils_conn.cursor.return_value.__enter__.return_value


@pytest.fixture
def mock_subprocess_run(mocker: MockerFixture):
    """Patch subprocess.run as used by database.utils.

    Replaces: database.utils.subprocess.run.
    Kind: mock.
    Behaviour: returns a successful ``CompletedProcess`` with empty stderr.
    Not exercised: real ``psql`` / ``pg_dump`` processes.
    Scope: function (call counts must not leak between tests).
    """
    return mocker.patch(
        "database.utils.subprocess.run",
        autospec=True,
        return_value=CompletedProcess(args=[], returncode=0, stderr=""),
    )


@pytest.fixture
def mock_execute_sql_file(mocker: MockerFixture):
    """Patch execute_sql_file as used by database.utils.

    Replaces: database.utils.execute_sql_file.
    Kind: mock.
    Behaviour: does nothing.
    Not exercised: running ``psql``.
    Scope: function (call counts must not leak between tests).
    """
    return mocker.patch("database.utils.execute_sql_file", autospec=True)


@pytest.fixture
def mock_ensure_version_table(mocker: MockerFixture):
    """Patch ensure_version_table as used by database.utils.

    Replaces: database.utils.ensure_version_table.
    Kind: mock.
    Behaviour: does nothing.
    Not exercised: creating the version table.
    Scope: function (call counts must not leak between tests).
    """
    return mocker.patch("database.utils.ensure_version_table", autospec=True)


@pytest.fixture
def mock_mark_version_applied(mocker: MockerFixture):
    """Patch mark_version_applied as used by database.utils.

    Replaces: database.utils.mark_version_applied.
    Kind: mock.
    Behaviour: does nothing.
    Not exercised: recording the version in the database.
    Scope: function (call counts must not leak between tests).
    """
    return mocker.patch("database.utils.mark_version_applied", autospec=True)


@pytest.fixture
def mock_get_applied_version(mocker: MockerFixture):
    """Patch get_applied_version as used by database.utils.

    Replaces: database.utils.get_applied_version.
    Kind: stub.
    Behaviour: returns an empty set until configured by the test.
    Not exercised: reading the version table.
    Scope: function (tests set the applied versions).
    """
    return mocker.patch("database.utils.get_applied_version", autospec=True, return_value=set())


@pytest.fixture
def mock_secrets(mocker):
    """Patch the secrets generators used by database.utils.

    Replaces: database.utils.secrets.token_urlsafe, database.utils.secrets.token_bytes.
    Kind: stub.
    Behaviour: ``token_urlsafe`` returns ``"generated"``, ``token_bytes`` returns ``bytes(range(16))``.
    Not exercised: real randomness.
    Scope: function (tests may override the returns).
    """
    return type(
        "Secrets",
        (),
        {
            "token_urlsafe": mocker.patch("database.utils.secrets.token_urlsafe", autospec=True, return_value="generated"),
            "token_bytes": mocker.patch("database.utils.secrets.token_bytes", autospec=True, return_value=bytes(range(16))),
        },
    )


@pytest.fixture
def schema_files(tmp_path):
    """Create two schema files and return their paths.

    Replaces: nothing (writes under ``tmp_path``).
    Kind: fake.
    Behaviour: returns ``[a.sql, b.sql]``, both existing and empty.
    Not exercised: real schema content.
    Scope: function (files live under the per-test ``tmp_path``).
    """
    paths = [tmp_path / "a.sql", tmp_path / "b.sql"]
    [path.write_text("") for path in paths]
    return paths


@pytest.fixture
def upgrades_settings(make_db_kwargs, tmp_path):
    """Provide settings whose upgrades directory holds upgrade_1.sql and upgrade_2.sql.

    Replaces: nothing (writes under ``tmp_path``).
    Kind: fake.
    Behaviour: ``upgrades_dir`` contains the two empty upgrade files.
    Not exercised: real upgrade SQL.
    Scope: function (files live under the per-test ``tmp_path``).
    """
    [(tmp_path / name).write_text("") for name in ("upgrade_1.sql", "upgrade_2.sql")]
    return DbSettings(**make_db_kwargs(upgrades_dir=tmp_path))


@pytest.fixture
def stub_safe_encrypt(mocker):
    """Patch safe_encrypt as used by set_admin_password.

    Replaces: database.utils.safe_encrypt.
    Kind: stub.
    Behaviour: returns ``"hashed"``.
    Not exercised: the hashing algorithm.
    Scope: function (call counts must not leak between tests).
    """
    return mocker.patch("database.utils.safe_encrypt", autospec=True, return_value="hashed")


# --- external_database ---


@pytest.fixture
def mock_external_utils(mocker: MockerFixture):
    """Patch the database.utils helpers imported by database.external_database.

    Replaces: database.external_database.{connect, is_database_empty, apply_schema, apply_missing_upgrades, dump_database, drop_owned_objects}.
    Kind: mock.
    Behaviour: ``is_database_empty`` returns False, the others do nothing; exposed as attributes of a namespace.
    Not exercised: real PostgreSQL access.
    Scope: function (call counts must not leak between tests).
    """
    names = ("connect", "is_database_empty", "apply_schema", "apply_missing_upgrades", "dump_database", "drop_owned_objects")
    patched = {name: mocker.patch(f"database.external_database.{name}", autospec=True) for name in names}
    patched["is_database_empty"].return_value = False
    return SimpleNamespace(**patched)


@pytest.fixture
def external_db(external_settings: ExternalDbSettings):
    """Provide an ExternalDatabase built on ``external_settings``.

    Replaces: nothing.
    Kind: data.
    Behaviour: real backend, collaborators are patched by the test.
    Not exercised: nothing.
    Scope: function (settings live under the per-test ``tmp_path``).
    """
    return ExternalDatabase(external_settings)


# --- internal_database ---


@pytest.fixture
def mock_cluster(mocker: MockerFixture):
    """Patch the postgres_cluster functions used by database.internal_database.

    Replaces: database.internal_database.postgres_cluster.{ensure_running, is_initialized, is_running, start, stop, data_major_version}.
    Kind: mock.
    Behaviour: the cluster is initialized and running; ``start``/``stop``/``ensure_running`` do nothing; exposed as attributes of a namespace.
    Not exercised: real ``pg_ctl`` processes.
    Scope: function (call counts must not leak between tests).
    """
    names = ("ensure_running", "is_initialized", "is_running", "start", "stop", "data_major_version")
    patched = {name: mocker.patch(f"database.internal_database.postgres_cluster.{name}", autospec=True) for name in names}
    patched["is_initialized"].return_value = True
    patched["is_running"].return_value = True
    return SimpleNamespace(**patched)


@pytest.fixture
def mock_internal_utils(mocker: MockerFixture):
    """Patch the database.utils helpers imported by database.internal_database.

    Replaces: database.internal_database.{connect, is_database_empty, apply_schema, apply_missing_upgrades, dump_database, drop_owned_objects, execute_sql_file}.
    Kind: mock.
    Behaviour: ``is_database_empty`` returns False, the others do nothing; exposed as attributes of a namespace.
    Not exercised: real PostgreSQL access and ``psql``.
    Scope: function (call counts must not leak between tests).
    """
    names = (
        "connect",
        "is_database_empty",
        "apply_schema",
        "apply_missing_upgrades",
        "dump_database",
        "drop_owned_objects",
        "execute_sql_file",
    )
    patched = {name: mocker.patch(f"database.internal_database.{name}", autospec=True) for name in names}
    patched["is_database_empty"].return_value = False
    return SimpleNamespace(**patched)


@pytest.fixture
def internal_db(internal_settings: InternalDbSettings) -> InternalDatabase:
    """Provide an InternalDatabase built on ``internal_settings``.

    Replaces: nothing.
    Kind: data.
    Behaviour: real backend, collaborators are patched by the test.
    Not exercised: nothing.
    Scope: function (settings live under the per-test ``tmp_path``).
    """
    return InternalDatabase(internal_settings)


@pytest.fixture
def mock_psycopg_connect(mocker: MockerFixture):
    """Patch psycopg.connect as used by database.internal_database.

    Replaces: database.internal_database.psycopg.connect.
    Kind: mock.
    Behaviour: returns a connection mock.
    Not exercised: real PostgreSQL connection.
    Scope: function (call counts must not leak between tests).
    """
    return mocker.patch("database.internal_database.psycopg.connect", autospec=True)


@pytest.fixture
def mock_admin_connect(mocker: MockerFixture):
    """Patch InternalDatabase._admin_connect.

    Replaces: database.internal_database.InternalDatabase._admin_connect.
    Kind: mock.
    Behaviour: returns a context-manager connection.
    Not exercised: real admin connection.
    Scope: function (call counts must not leak between tests).
    """
    return mocker.patch.object(InternalDatabase, "_admin_connect", autospec=True)


@pytest.fixture
def mock_admin_cursor(mock_admin_connect):
    """Provide the cursor opened through ``with self._admin_connect() as conn, conn.cursor() as cur``.

    Replaces: nothing (configures ``mock_admin_connect``).
    Kind: mock.
    Behaviour: ``execute``/``fetchone`` return MagicMocks until configured by the test.
    Not exercised: real SQL execution.
    Scope: function (call counts must not leak between tests).
    """
    return mock_admin_connect.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value


@pytest.fixture
def mock_configure_new_database(mocker: MockerFixture):
    """Patch InternalDatabase._configure_new_database.

    Replaces: database.internal_database.InternalDatabase._configure_new_database.
    Kind: mock.
    Behaviour: does nothing.
    Not exercised: schema ownership and max_connections tuning.
    Scope: function (call counts must not leak between tests).
    """
    return mocker.patch.object(InternalDatabase, "_configure_new_database", autospec=True)


@pytest.fixture
def mock_prepare(mocker: MockerFixture):
    """Patch InternalDatabase.prepare.

    Replaces: database.internal_database.InternalDatabase.prepare.
    Kind: mock.
    Behaviour: does nothing.
    Not exercised: cluster bootstrap.
    Scope: function (call counts must not leak between tests).
    """
    return mocker.patch.object(InternalDatabase, "prepare", autospec=True)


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


# --- postgres_cluster ---


@pytest.fixture
def mock_cluster_run(mocker: MockerFixture):
    """Patch subprocess.run as used by database.postgres_cluster.

    Replaces: database.postgres_cluster.subprocess.run.
    Kind: mock.
    Behaviour: returns a successful ``CompletedProcess`` with empty byte stderr.
    Not exercised: real ``pg_ctl`` processes.
    Scope: function (call counts must not leak between tests).
    """
    return mocker.patch(
        "database.postgres_cluster.subprocess.run",
        autospec=True,
        return_value=CompletedProcess(args=[], returncode=0, stderr=b""),
    )


@pytest.fixture
def mock_cluster_is_running(mocker: MockerFixture):
    """Patch postgres_cluster.is_running inside its own module.

    Replaces: database.postgres_cluster.is_running.
    Kind: stub.
    Behaviour: returns True until configured by the test.
    Not exercised: ``pg_ctl status``.
    Scope: function (tests set the answer).
    """
    return mocker.patch("database.postgres_cluster.is_running", autospec=True, return_value=True)


@pytest.fixture
def mock_port_in_use(mocker: MockerFixture):
    """Patch postgres_cluster._port_in_use.

    Replaces: database.postgres_cluster._port_in_use.
    Kind: stub.
    Behaviour: returns False (port free) until configured by the test.
    Not exercised: real TCP probe.
    Scope: function (tests set the answer).
    """
    return mocker.patch("database.postgres_cluster._port_in_use", autospec=True, return_value=False)


@pytest.fixture
def mock_net_connections(mocker):
    """Patch psutil.net_connections as used by postgres_cluster.

    Replaces: database.postgres_cluster.psutil.net_connections.
    Kind: stub.
    Behaviour: returns an empty list until configured by the test.
    Not exercised: real socket table.
    Scope: function (tests set the connections).
    """
    return mocker.patch("database.postgres_cluster.psutil.net_connections", autospec=True, return_value=[])


@pytest.fixture
def mock_socket(mocker):
    """Patch socket.socket as used by postgres_cluster.

    Replaces: database.postgres_cluster.socket.socket.
    Kind: mock.
    Behaviour: the socket is a context manager whose ``connect_ex`` returns 1 (refused).
    Not exercised: real TCP connection.
    Scope: function (call counts must not leak between tests).
    """
    patched = mocker.patch("database.postgres_cluster.socket.socket", autospec=True)
    patched.return_value.__enter__.return_value.connect_ex.return_value = 1
    return patched


@pytest.fixture
def mock_ensure_steps(mocker):
    """Patch the cluster steps called by ensure_running.

    Replaces: database.postgres_cluster.{is_initialized, initdb, is_running, start}.
    Kind: mock.
    Behaviour: initialized and running by default; exposed as attributes of a namespace.
    Not exercised: real cluster bootstrap.
    Scope: function (call counts must not leak between tests).
    """
    patched = {
        name: mocker.patch(f"database.postgres_cluster.{name}", autospec=True)
        for name in ("is_initialized", "initdb", "is_running", "start")
    }
    patched["is_initialized"].return_value = True
    patched["is_running"].return_value = True
    return SimpleNamespace(**patched)


# --- factory ---


@pytest.fixture
def stub_database() -> DatabaseBackend:
    """Provide a database backend returned by patched builders.

    Replaces: nothing.
    Kind: mock.
    Behaviour: autospec instance of ``DatabaseBackend``; its interactions can be asserted.
    Not exercised: real database operations.
    Scope: function (call counts must not leak between tests).
    """
    return create_autospec(DatabaseBackend, instance=True, spec_set=True)


@pytest.fixture
def mock_add_database(mocker: MockerFixture, stub_database: DatabaseBackend):
    """Patch add_database as used by create_database.

    Replaces: database.factory.add_database.
    Kind: mock.
    Behaviour: returns ``stub_database``.
    Not exercised: dynamic backend loading.
    Scope: function (call counts must not leak between tests).
    """
    return mocker.patch("database.factory.add_database", autospec=True, return_value=stub_database)


@pytest.fixture
def mock_create_database(mocker: MockerFixture, stub_database: DatabaseBackend):
    """Patch create_database as used by build_database.

    Replaces: database.factory.create_database.
    Kind: mock.
    Behaviour: returns ``stub_database``.
    Not exercised: backend selection.
    Scope: function (call counts must not leak between tests).
    """
    return mocker.patch("database.factory.create_database", autospec=True, return_value=stub_database)


@pytest.fixture
def mock_factory_class(mocker: MockerFixture):
    """Patch factory_class as used by add_database.

    Replaces: database.factory.factory_class.
    Kind: mock.
    Behaviour: returns a backend class mock whose ``settings_cls`` is a settings class mock.
    Not exercised: dynamic module import.
    Scope: function (call counts must not leak between tests).
    """
    backend_cls = create_autospec(ExternalDatabase)
    backend_cls.settings_cls = create_autospec(ExternalDbSettings)
    return mocker.patch("database.factory.factory_class", autospec=True, return_value=backend_cls)
