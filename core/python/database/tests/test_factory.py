"""Tests for database.factory module."""

from pathlib import Path

import pytest

from database.factory import add_database, build_database, create_database
from utils.utils_for_unit_tests import compare


def _kwargs(tmp_path: Path, **overrides: object) -> dict:
    return {
        "db_host": None,
        "db_port": 5432,
        "db_user": "app_user",
        "password": "app-pwd",
        "db_name": "app_db",
        "workarea_path": tmp_path / "workarea",
        "pg_dir": tmp_path / "pg",
        **overrides,
    }


def test_add_database_valid_resolves_backend_class_from_mode(mock_factory_class) -> None:
    """Test add_database asks the factory for the backend class of the mode."""
    add_database("external", host="h")

    mock_factory_class.assert_called_once_with(name="external", package="database")


def test_add_database_valid_builds_settings_from_kwargs(mock_factory_class) -> None:
    """Test add_database builds the settings model with the keyword arguments."""
    add_database("external", host="h")

    mock_factory_class.return_value.settings_cls.assert_called_once_with(host="h")


def test_add_database_valid_builds_backend_from_settings(mock_factory_class) -> None:
    """Test add_database instantiates the backend with the settings."""
    add_database("external", host="h")

    mock_factory_class.return_value.assert_called_once_with(
        settings=mock_factory_class.return_value.settings_cls.return_value
    )


def test_add_database_valid_returns_backend_instance(mock_factory_class) -> None:
    """Test add_database returns the backend instance."""
    assert compare("is", add_database("external", host="h"), mock_factory_class.return_value.return_value)


def test_add_database_invalid_propagates_unknown_mode(mock_factory_class) -> None:
    """Test add_database propagates the import error of an unknown mode."""
    mock_factory_class.side_effect = ModuleNotFoundError("no module")

    with pytest.raises(ModuleNotFoundError):
        add_database("unknown")  # type: ignore[arg-type]


def test_create_database_valid_external_uses_db_host(mock_add_database, tmp_path) -> None:
    """Test a db_host selects the external backend with its connection settings."""
    create_database(**_kwargs(tmp_path, db_host="db.example.com"))

    mock_add_database.assert_called_once_with(
        mode="external",
        host="db.example.com",
        port=5432,
        database="app_db",
        user="app_user",
        password="app-pwd",
        psql_path=tmp_path / "pg" / "bin" / "psql",
        schema_paths=[],
        allow_schema_creation=True,
    )


@pytest.mark.parametrize(
    ("overrides", "admin_user", "admin_password", "schema_paths"),
    [
        pytest.param({}, "postgres", "postgres", [], id="defaults"),
        pytest.param(
            {"admin_user": "root", "admin_password": "secret", "schema_paths": [Path("/s.sql")]},
            "root",
            "secret",
            [Path("/s.sql")],
            id="explicit",
        ),
    ],
)
def test_create_database_valid_internal_uses_cluster_under_workarea(
    mock_add_database, tmp_path, overrides, admin_user, admin_password, schema_paths
) -> None:
    """Test no db_host selects the internal backend with a cluster under the workarea."""
    create_database(**_kwargs(tmp_path, **overrides))

    mock_add_database.assert_called_once_with(
        mode="internal",
        host="localhost",
        port=5432,
        database="app_db",
        user="app_user",
        password="app-pwd",
        psql_path=tmp_path / "pg" / "bin" / "psql",
        schema_paths=schema_paths,
        pg_dir=tmp_path / "pg",
        pg_data=tmp_path / "workarea" / "var" / "db",
        log_path=tmp_path / "workarea" / "logs" / "postgres.log",
        admin_user=admin_user,
        admin_password=admin_password,
    )


def test_create_database_valid_does_not_prepare_backend(mock_add_database, stub_database, tmp_path) -> None:
    """Test create_database leaves the database untouched."""
    create_database(**_kwargs(tmp_path))

    stub_database.prepare.assert_not_called()


def test_create_database_valid_returns_backend(mock_add_database, stub_database, tmp_path) -> None:
    """Test create_database returns the backend built by add_database."""
    assert compare("is", create_database(**_kwargs(tmp_path)), stub_database)


@pytest.mark.parametrize("db_host", [None, "db.example.com"])
def test_create_database_invalid_requires_pg_dir(mock_add_database, tmp_path, db_host) -> None:
    """Test create_database raises ValueError without pg_dir."""
    with pytest.raises(ValueError, match="pg_dir"):
        create_database(**_kwargs(tmp_path, db_host=db_host, pg_dir=None))


def test_build_database_valid_creates_backend_with_given_arguments(mock_create_database, tmp_path) -> None:
    """Test build_database forwards its arguments to create_database."""
    build_database(schema_paths=[tmp_path / "s.sql"], **_kwargs(tmp_path))

    mock_create_database.assert_called_once_with(
        schema_paths=[tmp_path / "s.sql"],
        db_host=None,
        db_port=5432,
        db_user="app_user",
        password="app-pwd",
        db_name="app_db",
        workarea_path=tmp_path / "workarea",
        pg_dir=tmp_path / "pg",
        admin_user="postgres",
        admin_password="postgres",
    )


def test_build_database_valid_prepares_then_initializes(mock_create_database, stub_database, tmp_path) -> None:
    """Test build_database prepares the backend before initializing it."""
    build_database(schema_paths=[], **_kwargs(tmp_path))

    assert compare("eq", [call[0] for call in stub_database.method_calls], ["prepare", "initialize"])


def test_build_database_valid_returns_backend(mock_create_database, stub_database, tmp_path) -> None:
    """Test build_database returns the prepared backend."""
    assert compare("is", build_database(schema_paths=[], **_kwargs(tmp_path)), stub_database)


def test_build_database_invalid_propagates_missing_pg_dir(mock_create_database, tmp_path) -> None:
    """Test build_database propagates the ValueError raised by create_database."""
    mock_create_database.side_effect = ValueError("pg_dir required")

    with pytest.raises(ValueError, match="pg_dir"):
        build_database(schema_paths=[], **_kwargs(tmp_path, pg_dir=None))
