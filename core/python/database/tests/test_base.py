"""Tests for database.base module."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from database.base import DbSettings, ExternalDbSettings, InternalDbSettings
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    ("attribute", "expected"),
    [
        ("host", "localhost"),
        ("port", 5432),
        ("upgrades_dir", None),
        ("target_version", None),
    ],
)
def test_dbsettings_valid_uses_defaults(make_db_kwargs, attribute, expected) -> None:
    """Test optional DbSettings fields fall back to their defaults."""
    settings = DbSettings(**make_db_kwargs())

    assert compare("eq", getattr(settings, attribute), expected)


@pytest.mark.parametrize(
    ("overrides", "attribute", "expected"),
    [
        ({"host": "db.example.com"}, "host", "db.example.com"),
        ({"port": 6543}, "port", 6543),
        ({"upgrades_dir": Path("/upgrades")}, "upgrades_dir", Path("/upgrades")),
        ({"target_version": "1.0.0"}, "target_version", "1.0.0"),
    ],
)
def test_dbsettings_valid_overrides_defaults(make_db_kwargs, overrides, attribute, expected) -> None:
    """Test optional DbSettings fields accept explicit values."""
    settings = DbSettings(**make_db_kwargs(**overrides))

    assert compare("eq", getattr(settings, attribute), expected)


@pytest.mark.parametrize("field", ["database", "user", "password", "psql_path", "schema_paths"])
def test_dbsettings_invalid_raises_on_missing_required_field(make_db_kwargs, field) -> None:
    """Test DbSettings rejects a missing required field."""
    with pytest.raises(ValidationError):
        DbSettings(**make_db_kwargs(without=(field,)))


@pytest.mark.parametrize(
    ("attribute", "expected"),
    [
        ("admin_database", "postgres"),
        ("admin_user", "postgres"),
        ("admin_password", "admin"),
        ("template", "template0"),
        ("socket_dir", None),
        ("encoding", "UTF8"),
        ("locale", "en_US.utf8"),
        ("max_connections", None),
    ],
)
def test_internaldbsettings_valid_uses_defaults(make_internal_settings, attribute, expected) -> None:
    """Test optional InternalDbSettings fields fall back to their defaults."""
    assert compare("eq", getattr(make_internal_settings(), attribute), expected)


@pytest.mark.parametrize(
    ("overrides", "attribute", "expected"),
    [
        ({"admin_database": "admin_db"}, "admin_database", "admin_db"),
        ({"admin_user": "root"}, "admin_user", "root"),
        ({"admin_password": "secret"}, "admin_password", "secret"),
        ({"template": "template1"}, "template", "template1"),
        ({"socket_dir": Path("/pg/run")}, "socket_dir", Path("/pg/run")),
        ({"encoding": "LATIN1"}, "encoding", "LATIN1"),
        ({"locale": "fr_FR.utf8"}, "locale", "fr_FR.utf8"),
        ({"max_connections": 512}, "max_connections", 512),
    ],
)
def test_internaldbsettings_valid_overrides_defaults(
    make_internal_settings, overrides, attribute, expected
) -> None:
    """Test optional InternalDbSettings fields accept explicit values."""
    assert compare("eq", getattr(make_internal_settings(**overrides), attribute), expected)


@pytest.mark.parametrize("field", ["admin_password", "pg_dir", "pg_data", "log_path"])
def test_internaldbsettings_invalid_raises_on_missing_required_field(make_internal_kwargs, field) -> None:
    """Test InternalDbSettings rejects a missing required field."""
    with pytest.raises(ValidationError):
        InternalDbSettings(**make_internal_kwargs(without=(field,)))


def test_pg_bin_valid_joins_pg_dir_and_bin(make_internal_settings) -> None:
    """Test pg_bin is the ``bin`` directory under pg_dir."""
    settings = make_internal_settings(pg_dir=Path("/opt/postgres"))

    assert compare("eq", settings.pg_bin, Path("/opt/postgres/bin"))


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        pytest.param({}, False, id="default"),
        pytest.param({"allow_schema_creation": True}, True, id="override"),
    ],
)
def test_externaldbsettings_valid_allow_schema_creation(make_external_settings, overrides, expected) -> None:
    """Test schema creation is disabled by default and can be enabled."""
    assert compare("eq", make_external_settings(**overrides).allow_schema_creation, expected)
