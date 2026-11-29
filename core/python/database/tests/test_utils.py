"""Tests for database.utils module."""

import contextlib
import os
from subprocess import CompletedProcess
from unittest.mock import call

import click
import pytest

from database.base import DbSettings
from database.utils import (
    DEFAULT_DB_PASSWORD,
    SCHEMA_VERSION_TABLE,
    DatabaseDumpError,
    SqlFileError,
    apply_missing_upgrades,
    apply_schema,
    connect,
    drop_owned_objects,
    dump_database,
    ensure_version_table,
    execute_sql_file,
    get_applied_version,
    is_database_empty,
    mark_version_applied,
    resolve_admin_password,
    resolve_db_password,
    safe_encrypt,
    set_admin_password,
    upgrade_files,
    version_from_upgrade_file,
)
from utils.utils_for_unit_tests import compare

# Produced by kbot's own 'utils.SafeEncrypt("K0nversOK!")' with the salt bytes(range(16)).
KBOT_REFERENCE = "YmU0NGU5ZDBmODFhODhkZjZmOGZhNzBlYmQzZjk1OGRlNTk2MzVlYTkwYTMwNzU5OTk3MjFlMmM4NGI5NjdhZSQAAQIDBAUGBwgJCgsMDQ4P"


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


@pytest.mark.parametrize(
    ("kwargs", "dbname"),
    [
        pytest.param({}, "db", id="settings-database"),
        pytest.param({"database": "other_db"}, "other_db", id="override-database"),
    ],
)
def test_connect_valid_connects_with_settings(mock_utils_connect, db_settings, kwargs, dbname) -> None:
    """Test connect forwards the settings and the requested database to psycopg."""
    connect(db_settings, **kwargs)

    mock_utils_connect.assert_called_once_with(
        host="localhost", port=5432, dbname=dbname, user="user", password="password"
    )


def test_connect_valid_returns_connection(mock_utils_connect, db_settings) -> None:
    """Test connect returns the psycopg connection."""
    assert compare("is", connect(db_settings), mock_utils_connect.return_value)


def test_execute_sql_file_valid_invokes_psql(mock_subprocess_run, db_settings, tmp_path) -> None:
    """Test execute_sql_file runs psql with the connection arguments and the password in the environment."""
    execute_sql_file(db_settings, tmp_path / "script.sql")

    mock_subprocess_run.assert_called_once_with(
        [
            str(db_settings.psql_path),
            "-v",
            "ON_ERROR_STOP=1",
            "-q",
            "-h",
            "localhost",
            "-p",
            "5432",
            "-U",
            "user",
            "-d",
            "db",
            "-f",
            str(tmp_path / "script.sql"),
        ],
        env={**os.environ, "PGPASSWORD": "password"},
        check=False,
        capture_output=True,
        text=True,
    )


def test_execute_sql_file_invalid_raises_when_psql_fails(mock_subprocess_run, db_settings, tmp_path) -> None:
    """Test a failing psql raises SqlFileError with its stderr."""
    mock_subprocess_run.return_value = CompletedProcess(args=[], returncode=1, stderr="boom")

    with pytest.raises(SqlFileError, match="boom"):
        execute_sql_file(db_settings, tmp_path / "script.sql")


def test_ensure_version_table_valid_runs_one_statement(mock_utils_cursor, db_settings) -> None:
    """Test ensure_version_table runs a single statement."""
    ensure_version_table(db_settings)

    mock_utils_cursor.execute.assert_called_once()


def test_ensure_version_table_valid_creates_version_table(mock_utils_cursor, db_settings) -> None:
    """Test the statement creates the schema version table."""
    ensure_version_table(db_settings)

    assert compare("in", f"CREATE TABLE IF NOT EXISTS {SCHEMA_VERSION_TABLE}", mock_utils_cursor.execute.call_args.args[0])


def test_get_applied_version_valid_returns_versions(
    mock_ensure_version_table, mock_utils_cursor, db_settings
) -> None:
    """Test the applied versions are returned as a set."""
    mock_utils_cursor.fetchall.return_value = [("1.0.0",), ("1.0.1",)]

    assert compare("eq", get_applied_version(db_settings), {"1.0.0", "1.0.1"})


def test_get_applied_version_valid_ensures_table_first(
    mock_ensure_version_table, mock_utils_cursor, db_settings
) -> None:
    """Test the version table is created before it is read."""
    mock_utils_cursor.fetchall.return_value = []

    get_applied_version(db_settings)

    mock_ensure_version_table.assert_called_once_with(db_settings)


def test_mark_version_applied_valid_inserts_version_parameter(mock_utils_cursor, db_settings) -> None:
    """Test the version is passed as a bind parameter."""
    mark_version_applied(db_settings, "1.0.0")

    assert compare("eq", mock_utils_cursor.execute.call_args.args[1], ("1.0.0",))


def test_mark_version_applied_valid_inserts_into_version_table(mock_utils_cursor, db_settings) -> None:
    """Test the insert targets the schema version table."""
    mark_version_applied(db_settings, "1.0.0")

    assert compare("in", f"INSERT INTO {SCHEMA_VERSION_TABLE}", mock_utils_cursor.execute.call_args.args[0])


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        pytest.param((0,), True, id="no-table"),
        pytest.param((3,), False, id="has-tables"),
        pytest.param(None, False, id="no-row"),
    ],
)
def test_is_database_empty_valid_reflects_table_count(mock_utils_cursor, db_settings, row, expected) -> None:
    """Test the database is empty only when the table count is zero."""
    mock_utils_cursor.fetchone.return_value = row

    assert compare("is", is_database_empty(db_settings), expected)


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


def test_apply_schema_valid_executes_existing_files_in_order(
    mock_execute_sql_file, mock_ensure_version_table, mock_mark_version_applied, make_db_kwargs, schema_files
) -> None:
    """Test every existing schema file is executed, dependencies first."""
    settings = DbSettings(**make_db_kwargs(schema_paths=schema_files))

    apply_schema(settings)

    assert compare(
        "eq",
        mock_execute_sql_file.call_args_list,
        [call(settings=settings, path=schema_files[0]), call(settings=settings, path=schema_files[1])],
    )


def test_apply_schema_valid_skips_missing_files(
    mock_execute_sql_file, mock_ensure_version_table, mock_mark_version_applied, make_db_kwargs, schema_files, tmp_path
) -> None:
    """Test a missing schema file is skipped while the others are executed."""
    settings = DbSettings(**make_db_kwargs(schema_paths=[tmp_path / "missing.sql", schema_files[0]]))

    apply_schema(settings)

    assert compare("eq", mock_execute_sql_file.call_args_list, [call(settings=settings, path=schema_files[0])])


def test_apply_schema_valid_noop_when_no_schema_file_exists(
    mock_execute_sql_file, mock_ensure_version_table, mock_mark_version_applied, db_settings
) -> None:
    """Test nothing is recorded when no schema file exists."""
    apply_schema(db_settings)

    mock_ensure_version_table.assert_not_called()


def test_apply_schema_valid_ensures_version_table(
    mock_execute_sql_file, mock_ensure_version_table, mock_mark_version_applied, make_db_kwargs, schema_files
) -> None:
    """Test the version table is ensured after applying a schema."""
    settings = DbSettings(**make_db_kwargs(schema_paths=schema_files))

    apply_schema(settings)

    mock_ensure_version_table.assert_called_once_with(settings=settings)


def test_apply_schema_valid_marks_target_version(
    mock_execute_sql_file, mock_ensure_version_table, mock_mark_version_applied, make_db_kwargs, schema_files
) -> None:
    """Test the target version is recorded once the schema is applied."""
    settings = DbSettings(**make_db_kwargs(schema_paths=schema_files, target_version="2.0.0"))

    apply_schema(settings)

    mock_mark_version_applied.assert_called_once_with(settings=settings, version="2.0.0")


def test_apply_schema_valid_skips_marking_without_target_version(
    mock_execute_sql_file, mock_ensure_version_table, mock_mark_version_applied, make_db_kwargs, schema_files
) -> None:
    """Test no version is recorded without a target version."""
    apply_schema(DbSettings(**make_db_kwargs(schema_paths=schema_files)))

    mock_mark_version_applied.assert_not_called()


def test_upgrade_files_valid_returns_empty_without_upgrades_dir(db_settings) -> None:
    """Test no upgrade file is listed without an upgrades directory."""
    assert compare("eq", upgrade_files(db_settings), [])


def test_upgrade_files_valid_returns_sorted_upgrade_files(make_db_kwargs, tmp_path) -> None:
    """Test only upgrade_*.sql files are listed, sorted."""
    [(tmp_path / name).write_text("") for name in ("upgrade_2.sql", "upgrade_1.sql", "notes.txt", "other.sql")]
    settings = DbSettings(**make_db_kwargs(upgrades_dir=tmp_path))

    assert compare("eq", upgrade_files(settings), [tmp_path / "upgrade_1.sql", tmp_path / "upgrade_2.sql"])


@pytest.mark.parametrize(
    ("name", "expected"),
    [("upgrade_1.2.3.sql", "1.2.3"), ("upgrade_10.sql", "10"), ("plain.sql", "plain")],
)
def test_version_from_upgrade_file_valid_strips_prefix_and_suffix(name, expected, tmp_path) -> None:
    """Test the version is the file stem without the upgrade_ prefix."""
    assert compare("eq", version_from_upgrade_file(tmp_path / name), expected)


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


def test_apply_missing_upgrades_valid_executes_only_missing_versions(
    mock_execute_sql_file, mock_mark_version_applied, mock_get_applied_version, upgrades_settings, tmp_path
) -> None:
    """Test only the upgrades not yet recorded are executed."""
    mock_get_applied_version.return_value = {"1"}

    apply_missing_upgrades(upgrades_settings)

    assert compare(
        "eq",
        mock_execute_sql_file.call_args_list,
        [call(settings=upgrades_settings, path=tmp_path / "upgrade_2.sql")],
    )


def test_apply_missing_upgrades_valid_marks_only_missing_versions(
    mock_execute_sql_file, mock_mark_version_applied, mock_get_applied_version, upgrades_settings
) -> None:
    """Test only the upgrades just applied are recorded."""
    mock_get_applied_version.return_value = {"1"}

    apply_missing_upgrades(upgrades_settings)

    assert compare("eq", mock_mark_version_applied.call_args_list, [call(settings=upgrades_settings, version="2")])


def test_apply_missing_upgrades_valid_applies_nothing_when_up_to_date(
    mock_execute_sql_file, mock_mark_version_applied, mock_get_applied_version, upgrades_settings
) -> None:
    """Test nothing is executed when every version is recorded."""
    mock_get_applied_version.return_value = {"1", "2"}

    apply_missing_upgrades(upgrades_settings)

    mock_execute_sql_file.assert_not_called()


@pytest.mark.parametrize(
    ("db_password", "no_password", "expected"),
    [
        pytest.param("explicit", False, ("explicit", None), id="explicit"),
        pytest.param("explicit", True, ("explicit", None), id="explicit-over-no-password"),
        pytest.param(None, True, ("generated", "generated"), id="generated"),
        pytest.param(None, False, (DEFAULT_DB_PASSWORD, None), id="default"),
    ],
)
def test_resolve_db_password_valid_picks_password(mock_secrets, db_password, no_password, expected) -> None:
    """Test the explicit password wins, then a generated one, then the default."""
    assert compare("eq", resolve_db_password(db_password, no_password=no_password), expected)


@pytest.mark.parametrize(
    ("env", "no_password", "expected"),
    [
        pytest.param("from-env", False, ("from-env", None), id="env"),
        pytest.param("from-env", True, ("from-env", None), id="env-over-no-password"),
        pytest.param("", True, ("generated", "generated"), id="generated"),
    ],
)
def test_resolve_admin_password_valid_picks_password(
    mock_secrets, monkeypatch, env, no_password, expected
) -> None:
    """Test the environment password wins, then a generated one."""
    monkeypatch.setenv("KBOT_ADMIN_PASSWORD", env)

    assert compare("eq", resolve_admin_password(no_password=no_password), expected)


def test_resolve_admin_password_invalid_raises_without_env_or_flag(monkeypatch) -> None:
    """Test a missing admin password raises click.UsageError."""
    monkeypatch.delenv("KBOT_ADMIN_PASSWORD", raising=False)

    with pytest.raises(click.UsageError, match="KBOT_ADMIN_PASSWORD"):
        resolve_admin_password(no_password=False)


def test_drop_owned_objects_valid_drops_owned_by_current_user(mock_utils_cursor, db_settings) -> None:
    """Test the statement drops everything owned by the connected user."""
    drop_owned_objects(db_settings)

    mock_utils_cursor.execute.assert_called_once_with("DROP OWNED BY CURRENT_USER")


def test_drop_owned_objects_valid_commits(mock_utils_conn, mock_utils_cursor, db_settings) -> None:
    """Test the drop is committed."""
    drop_owned_objects(db_settings)

    mock_utils_conn.commit.assert_called_once_with()


def test_dump_database_valid_invokes_pg_dump_next_to_psql(mock_subprocess_run, db_settings, tmp_path) -> None:
    """Test pg_dump runs with the connection arguments and the password in the environment."""
    dump_database(db_settings, tmp_path / "dump.sql")

    mock_subprocess_run.assert_called_once_with(
        [
            str(db_settings.psql_path.with_name("pg_dump")),
            "-h",
            "localhost",
            "-p",
            "5432",
            "-U",
            "user",
            "--no-privileges",
            "--no-owner",
            "-n",
            "public",
            "-f",
            str(tmp_path / "dump.sql"),
            "db",
        ],
        env={**os.environ, "PGPASSWORD": "password"},
        check=False,
        capture_output=True,
        text=True,
    )


def test_dump_database_valid_creates_parent_directory(mock_subprocess_run, db_settings, tmp_path) -> None:
    """Test the directory of the dump file is created."""
    dump_database(db_settings, tmp_path / "backups" / "dump.sql")

    assert compare("is", (tmp_path / "backups").is_dir(), True)  # noqa: FBT003


def test_dump_database_invalid_raises_when_pg_dump_fails(mock_subprocess_run, db_settings, tmp_path) -> None:
    """Test a failing pg_dump raises DatabaseDumpError with its stderr."""
    mock_subprocess_run.return_value = CompletedProcess(args=[], returncode=1, stderr="boom")

    with pytest.raises(DatabaseDumpError, match="boom"):
        dump_database(db_settings, tmp_path / "dump.sql")


def test_safe_encrypt_valid_matches_kbot_reference_hash(mock_secrets) -> None:
    """Test the hash with the reference salt equals kbot's own hash."""
    assert compare("eq", safe_encrypt("K0nversOK!"), KBOT_REFERENCE)


def test_safe_encrypt_valid_generates_16_byte_salt(mock_secrets) -> None:
    """Test a new salt has the size used by kbot."""
    safe_encrypt("K0nversOK!")

    mock_secrets.token_bytes.assert_called_once_with(16)


def test_safe_encrypt_valid_verifies_like_kbot_with_stored_salt() -> None:
    """Test hashing with a stored hash reuses its salt, so the stored hash verifies."""
    assert compare("eq", safe_encrypt("K0nversOK!", KBOT_REFERENCE), KBOT_REFERENCE)


def test_safe_encrypt_invalid_wrong_password_does_not_verify() -> None:
    """Test a wrong password does not reproduce the stored hash."""
    assert compare("ne", safe_encrypt("wrong", KBOT_REFERENCE), KBOT_REFERENCE)


def test_safe_encrypt_valid_uses_a_new_salt_each_time(mock_secrets) -> None:
    """Test two hashes of the same password differ when the salt differs."""
    mock_secrets.token_bytes.side_effect = [bytes(16), bytes(range(16))]

    assert compare("ne", safe_encrypt("K0nversOK!"), safe_encrypt("K0nversOK!"))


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


def test_set_admin_password_valid_stores_hashed_password_as_parameter(
    stub_safe_encrypt, mock_utils_cursor, db_settings
) -> None:
    """Test the hash, not the clear password, is the bind parameter."""
    set_admin_password(db_settings, "new-pwd")

    assert compare("eq", mock_utils_cursor.execute.call_args.args[1], ("hashed",))


def test_set_admin_password_valid_updates_account_table(stub_safe_encrypt, mock_utils_cursor, db_settings) -> None:
    """Test the update targets the users_im_account table."""
    set_admin_password(db_settings, "new-pwd")

    assert compare("in", "UPDATE users_im_account", mock_utils_cursor.execute.call_args.args[0])


def test_set_admin_password_valid_commits(stub_safe_encrypt, mock_utils_conn, mock_utils_cursor, db_settings) -> None:
    """Test the update is committed."""
    set_admin_password(db_settings, "new-pwd")

    mock_utils_conn.commit.assert_called_once_with()


def test_set_admin_password_invalid_raises_when_admin_account_is_missing(
    stub_safe_encrypt, mock_utils_cursor, db_settings
) -> None:
    """Test no updated row raises RuntimeError because the users load did not create 'admin'."""
    mock_utils_cursor.rowcount = 0

    with pytest.raises(RuntimeError, match="No 'admin' account"):
        set_admin_password(db_settings, "new-pwd")


def test_set_admin_password_invalid_does_not_commit_when_admin_account_is_missing(
    stub_safe_encrypt, mock_utils_conn, mock_utils_cursor, db_settings
) -> None:
    """Test nothing is committed when no admin account was updated."""
    mock_utils_cursor.rowcount = 0

    with contextlib.suppress(RuntimeError):
        set_admin_password(db_settings, "new-pwd")

    mock_utils_conn.commit.assert_not_called()
