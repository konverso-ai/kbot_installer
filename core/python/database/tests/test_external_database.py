"""Tests for database.external_database module."""

import contextlib

import pytest

from database.external_database import ExternalDatabase
from utils.utils_for_unit_tests import compare


def test_prepare_valid_checks_connection(mocker, external_db) -> None:
    """Test prepare delegates to check_connection."""
    mock_check = mocker.patch.object(ExternalDatabase, "check_connection", autospec=True)

    external_db.prepare()

    mock_check.assert_called_once_with(external_db)


def test_check_connection_valid_connects_with_settings(
    mock_external_utils, external_db, external_settings
) -> None:
    """Test check_connection opens a connection with the settings."""
    external_db.check_connection()

    mock_external_utils.connect.assert_called_once_with(external_settings)


def test_check_connection_valid_closes_connection(mock_external_utils, external_db) -> None:
    """Test check_connection leaves the connection context."""
    external_db.check_connection()

    mock_external_utils.connect.return_value.__exit__.assert_called_once()


def test_check_is_empty_valid_returns_true_when_empty_and_allowed(
    mock_external_utils, make_external_settings
) -> None:
    """Test an empty database is reported empty when schema creation is allowed."""
    mock_external_utils.is_database_empty.return_value = True
    db = ExternalDatabase(make_external_settings(allow_schema_creation=True))

    assert compare("is", db._check_is_empty(), True)  # noqa: FBT003, SLF001


def test_check_is_empty_valid_returns_false_when_not_empty(mock_external_utils, external_db) -> None:
    """Test a populated database is reported not empty."""
    assert compare("is", external_db._check_is_empty(), False)  # noqa: FBT003, SLF001


def test_check_is_empty_invalid_raises_when_empty_and_not_allowed(
    mock_external_utils, external_db
) -> None:
    """Test an empty database without schema creation permission raises RuntimeError."""
    mock_external_utils.is_database_empty.return_value = True

    with pytest.raises(RuntimeError, match="schema creation"):
        external_db._check_is_empty()  # noqa: SLF001


def test_initialize_valid_applies_schema_when_empty(
    mock_external_utils, make_external_settings
) -> None:
    """Test initialize applies the schema to an empty database."""
    mock_external_utils.is_database_empty.return_value = True
    settings = make_external_settings(allow_schema_creation=True)

    ExternalDatabase(settings).initialize()

    mock_external_utils.apply_schema.assert_called_once_with(settings)


def test_initialize_valid_skips_schema_when_not_empty(mock_external_utils, external_db) -> None:
    """Test initialize leaves a populated database untouched."""
    external_db.initialize()

    mock_external_utils.apply_schema.assert_not_called()


def test_initialize_invalid_does_not_apply_schema_when_creation_disabled(
    mock_external_utils, external_db
) -> None:
    """Test initialize applies no schema to an empty database when creation is disabled."""
    mock_external_utils.is_database_empty.return_value = True

    with contextlib.suppress(RuntimeError):
        external_db.initialize()

    mock_external_utils.apply_schema.assert_not_called()


def test_upgrade_valid_applies_upgrades_when_not_empty(
    mock_external_utils, external_db, external_settings
) -> None:
    """Test upgrade applies missing upgrades to a populated database."""
    external_db.upgrade()

    mock_external_utils.apply_missing_upgrades.assert_called_once_with(external_settings)


def test_upgrade_valid_skips_upgrades_when_empty(mock_external_utils, make_external_settings) -> None:
    """Test upgrade applies nothing to an empty database."""
    mock_external_utils.is_database_empty.return_value = True

    ExternalDatabase(make_external_settings(allow_schema_creation=True)).upgrade()

    mock_external_utils.apply_missing_upgrades.assert_not_called()


def test_backup_valid_dumps_database(
    mock_external_utils, external_db, external_settings, tmp_path
) -> None:
    """Test backup dumps the database into the given file."""
    external_db.backup(tmp_path / "dump.sql")

    mock_external_utils.dump_database.assert_called_once_with(external_settings, tmp_path / "dump.sql")


def test_backup_valid_returns_true(mock_external_utils, external_db, tmp_path) -> None:
    """Test backup always reports a dump was made."""
    assert compare("is", external_db.backup(tmp_path / "dump.sql"), True)  # noqa: FBT003


def test_destroy_valid_drops_objects_owned_by_user(
    mock_external_utils, external_db, external_settings
) -> None:
    """Test destroy drops the objects owned by the application user."""
    external_db.destroy()

    mock_external_utils.drop_owned_objects.assert_called_once_with(external_settings)
