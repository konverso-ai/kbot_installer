"""Tests for database.postgres_cluster module."""

from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import MagicMock, patch

import pytest

from database import postgres_cluster
from database.base import InternalDbSettings
from utils.utils_for_unit_tests import compare


@pytest.fixture
def settings(tmp_path: Path) -> InternalDbSettings:
    return InternalDbSettings(
        database="db",
        user="user",
        password="password",
        psql_path=tmp_path / "pg" / "bin" / "psql",
        schema_paths=[tmp_path / "schema.sql"],
        pg_dir=tmp_path / "pg",
        pg_data=tmp_path / "pg" / "data",
        log_path=tmp_path / "pg" / "logs" / "postgres.log",
        admin_password="admin",
    )


class TestIsInitialized:
    """Test cases for is_initialized."""

    def test_isinitialized_valid_returns_true_when_pgversion_exists(
        self, settings: InternalDbSettings
    ) -> None:
        settings.pg_data.mkdir(parents=True)
        (settings.pg_data / "PG_VERSION").write_text("16")

        assert postgres_cluster.is_initialized(settings) is True

    def test_isinitialized_valid_returns_false_when_missing(
        self, settings: InternalDbSettings
    ) -> None:
        assert postgres_cluster.is_initialized(settings) is False


class TestMajorVersion:
    """Test cases for major_version and data_major_version."""

    @pytest.mark.parametrize(
        ("version", "expected"),
        [("9.6.1", "9.6"), ("9.6", "9.6"), ("10.4", "10"), ("11", "11"), ("16.10", "16"), (" 16\n", "16")],
    )
    def test_majorversion_valid_matches_pgversion_file_format(self, version: str, expected: str) -> None:
        assert postgres_cluster.major_version(version) == expected

    def test_datamajorversion_valid_reads_pgversion(self, settings: InternalDbSettings) -> None:
        settings.pg_data.mkdir(parents=True)
        (settings.pg_data / "PG_VERSION").write_text("11\n")

        assert postgres_cluster.data_major_version(settings) == "11"

    def test_datamajorversion_valid_returns_none_when_not_initialized(self, settings: InternalDbSettings) -> None:
        assert postgres_cluster.data_major_version(settings) is None


class TestInitdb:
    """Test cases for initdb."""

    def test_initdb_valid_calls_pgctl_with_encoding_and_locale(
        self, settings: InternalDbSettings
    ) -> None:
        with patch("database.postgres_cluster.subprocess.run") as mock_run:
            mock_run.return_value = CompletedProcess(args=[], returncode=0)

            postgres_cluster.initdb(settings)

            called_args = mock_run.call_args.args[0]
            assert compare("in", str(settings.pg_bin / "pg_ctl"), called_args)
            assert compare("in", f"-E {settings.encoding}", called_args)
            assert compare("in", f"--locale={settings.locale}", called_args)
            assert compare("in", f"--username={settings.admin_user}", called_args)

    def test_initdb_valid_bootstraps_superuser_matching_admin_user(
        self, tmp_path: Path
    ) -> None:
        settings = InternalDbSettings(
            database="db",
            user="user",
            password="pwd",  # noqa: S106
            psql_path=tmp_path / "pg" / "bin" / "psql",
            schema_paths=[tmp_path / "schema.sql"],
            pg_dir=tmp_path / "pg",
            pg_data=tmp_path / "pg" / "data",
            log_path=tmp_path / "pg" / "logs" / "postgres.log",
            admin_password="admin",  # noqa: S106
            admin_user="custom_admin",
        )

        with patch("database.postgres_cluster.subprocess.run") as mock_run:
            mock_run.return_value = CompletedProcess(args=[], returncode=0)

            postgres_cluster.initdb(settings)

            called_args = mock_run.call_args.args[0]
            assert compare("in", "--username=custom_admin", called_args)

    def test_initdb_invalid_raises_when_pgctl_fails(
        self, settings: InternalDbSettings
    ) -> None:
        with patch("database.postgres_cluster.subprocess.run") as mock_run:
            mock_run.return_value = CompletedProcess(
                args=[], returncode=1, stderr=b"boom"
            )

            with pytest.raises(postgres_cluster.PostgresClusterError, match="boom"):
                postgres_cluster.initdb(settings)


class TestIsRunning:
    """Test cases for is_running."""

    def test_isrunning_valid_returns_true_on_zero_returncode(
        self, settings: InternalDbSettings
    ) -> None:
        with patch("database.postgres_cluster.subprocess.run") as mock_run:
            mock_run.return_value = CompletedProcess(args=[], returncode=0)

            assert postgres_cluster.is_running(settings) is True

    def test_isrunning_valid_returns_false_on_nonzero_returncode(
        self, settings: InternalDbSettings
    ) -> None:
        with patch("database.postgres_cluster.subprocess.run") as mock_run:
            mock_run.return_value = CompletedProcess(args=[], returncode=3)

            assert postgres_cluster.is_running(settings) is False

    def test_isrunning_invalid_raises_on_probe_failure(
        self, settings: InternalDbSettings
    ) -> None:
        with patch("database.postgres_cluster.subprocess.run") as mock_run:
            mock_run.return_value = CompletedProcess(args=[], returncode=127, stderr=b"libpq.so: not found")

            with pytest.raises(postgres_cluster.PostgresClusterError, match="127"):
                postgres_cluster.is_running(settings)


class TestStart:
    """Test cases for start."""

    def test_start_valid_raises_when_not_running_afterward(
        self, settings: InternalDbSettings
    ) -> None:
        with (
            patch("database.postgres_cluster.subprocess.run") as mock_run,
            patch("database.postgres_cluster.is_running", return_value=False),
            patch("database.postgres_cluster._port_in_use", return_value=False),
        ):
            mock_run.return_value = CompletedProcess(args=[], returncode=1)

            with pytest.raises(postgres_cluster.PostgresClusterError):
                postgres_cluster.start(settings)

    def test_start_invalid_includes_log_tail_in_error(
        self, settings: InternalDbSettings
    ) -> None:
        settings.log_path.parent.mkdir(parents=True)
        settings.log_path.write_text("FATAL:  lock file already exists\n")

        with (
            patch("database.postgres_cluster.subprocess.run") as mock_run,
            patch("database.postgres_cluster.is_running", return_value=False),
            patch("database.postgres_cluster._port_in_use", return_value=False),
        ):
            mock_run.return_value = CompletedProcess(args=[], returncode=1)

            with pytest.raises(
                postgres_cluster.PostgresClusterError,
                match="lock file already exists",
            ):
                postgres_cluster.start(settings)

    def test_start_valid_succeeds_when_running_afterward(
        self, settings: InternalDbSettings
    ) -> None:
        with (
            patch("database.postgres_cluster.subprocess.run") as mock_run,
            patch("database.postgres_cluster.is_running", return_value=True),
            patch("database.postgres_cluster._port_in_use", return_value=False),
        ):
            mock_run.return_value = CompletedProcess(args=[], returncode=0)

            postgres_cluster.start(settings)

            called_args = mock_run.call_args.args[0]
            assert compare("in", f"-p{settings.port}", called_args)

    def test_start_valid_includes_socket_dir_option_when_set(
        self, settings: InternalDbSettings
    ) -> None:
        settings.socket_dir = settings.pg_data.parent / "run"

        with (
            patch("database.postgres_cluster.subprocess.run") as mock_run,
            patch("database.postgres_cluster.is_running", return_value=True),
            patch("database.postgres_cluster._port_in_use", return_value=False),
        ):
            mock_run.return_value = CompletedProcess(args=[], returncode=0)

            postgres_cluster.start(settings)

            called_args = mock_run.call_args.args[0]
            assert compare("in", f"-k{settings.socket_dir}", called_args)
            assert compare("eq", settings.socket_dir.is_dir(), True)  # noqa: FBT003

    def test_start_invalid_raises_immediately_when_port_already_in_use(
        self, settings: InternalDbSettings
    ) -> None:
        with (
            patch("database.postgres_cluster.subprocess.run") as mock_run,
            patch("database.postgres_cluster._port_in_use", return_value=True),
            patch(
                "database.postgres_cluster._find_port_owner_pid", return_value=1234
            ),
        ):
            with pytest.raises(
                postgres_cluster.PostgresClusterError, match="PID 1234"
            ):
                postgres_cluster.start(settings)

            mock_run.assert_not_called()

    def test_start_invalid_reports_port_in_use_without_pid_when_unknown(
        self, settings: InternalDbSettings
    ) -> None:
        with (
            patch("database.postgres_cluster.subprocess.run"),
            patch("database.postgres_cluster._port_in_use", return_value=True),
            patch(
                "database.postgres_cluster._find_port_owner_pid", return_value=None
            ),
        ):
            with pytest.raises(
                postgres_cluster.PostgresClusterError,
                match=f"port {settings.port}",
            ):
                postgres_cluster.start(settings)


class TestStop:
    """Test cases for stop."""

    def test_stop_valid_calls_pgctl_stop(self, settings: InternalDbSettings) -> None:
        with patch("database.postgres_cluster.subprocess.run") as mock_run:
            postgres_cluster.stop(settings)

            called_args = mock_run.call_args.args[0]
            assert compare("in", "stop", called_args)
            assert compare("in", str(settings.pg_data), called_args)


class TestEnsureRunning:
    """Test cases for ensure_running."""

    def test_ensurerunning_valid_initializes_when_missing(
        self, settings: InternalDbSettings
    ) -> None:
        with (
            patch(
                "database.postgres_cluster.is_initialized", return_value=False
            ),
            patch("database.postgres_cluster.initdb") as mock_initdb,
            patch("database.postgres_cluster.is_running", return_value=True),
            patch("database.postgres_cluster.start") as mock_start,
        ):
            postgres_cluster.ensure_running(settings)

            mock_initdb.assert_called_once_with(settings)
            mock_start.assert_not_called()

    def test_ensurerunning_valid_starts_when_not_running(
        self, settings: InternalDbSettings
    ) -> None:
        with (
            patch("database.postgres_cluster.is_initialized", return_value=True),
            patch("database.postgres_cluster.initdb") as mock_initdb,
            patch("database.postgres_cluster.is_running", return_value=False),
            patch("database.postgres_cluster.start") as mock_start,
        ):
            postgres_cluster.ensure_running(settings)

            mock_initdb.assert_not_called()
            mock_start.assert_called_once_with(settings)

    def test_ensurerunning_valid_does_nothing_when_already_running(
        self, settings: InternalDbSettings
    ) -> None:
        with (
            patch("database.postgres_cluster.is_initialized", return_value=True),
            patch("database.postgres_cluster.initdb") as mock_initdb,
            patch("database.postgres_cluster.is_running", return_value=True),
            patch("database.postgres_cluster.start") as mock_start,
        ):
            postgres_cluster.ensure_running(settings)

            mock_initdb.assert_not_called()
            mock_start.assert_not_called()
