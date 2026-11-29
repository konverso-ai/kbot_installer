"""Tests for database.postgres_cluster module."""

import contextlib
from pathlib import Path
from types import SimpleNamespace

import psutil
import pytest

from database import postgres_cluster
from utils.utils_for_unit_tests import compare


def _listening(port: int, pid: int) -> SimpleNamespace:
    return SimpleNamespace(laddr=SimpleNamespace(port=port), status=psutil.CONN_LISTEN, pid=pid)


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


def test_is_initialized_valid_returns_true_when_pg_version_exists(internal_settings) -> None:
    """Test a data directory holding PG_VERSION is initialized."""
    internal_settings.pg_data.mkdir(parents=True)
    (internal_settings.pg_data / "PG_VERSION").write_text("16")

    assert compare("is", postgres_cluster.is_initialized(internal_settings), True)  # noqa: FBT003


def test_is_initialized_valid_returns_false_when_missing(internal_settings) -> None:
    """Test a data directory without PG_VERSION is not initialized."""
    assert compare("is", postgres_cluster.is_initialized(internal_settings), False)  # noqa: FBT003


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("9.6.1", "9.6"),
        ("9.6", "9.6"),
        ("10.4", "10"),
        ("11", "11"),
        ("16.10", "16"),
        (" 16\n", "16"),
    ],
)
def test_major_version_valid_matches_pg_version_file_format(version, expected) -> None:
    """Test the major part follows the X.Y before 10 and X from 10 rule."""
    assert compare("eq", postgres_cluster.major_version(version), expected)


def test_data_major_version_valid_reads_pg_version(internal_settings) -> None:
    """Test the version is read from PG_VERSION."""
    internal_settings.pg_data.mkdir(parents=True)
    (internal_settings.pg_data / "PG_VERSION").write_text("11\n")

    assert compare("eq", postgres_cluster.data_major_version(internal_settings), "11")


def test_data_major_version_valid_returns_none_when_not_initialized(internal_settings) -> None:
    """Test an uninitialized cluster has no version."""
    assert compare("is", postgres_cluster.data_major_version(internal_settings), None)


def test_initdb_valid_calls_pg_ctl_initdb(mock_cluster_run, internal_settings) -> None:
    """Test initdb runs pg_ctl with the data directory, encoding, locale and superuser."""
    postgres_cluster.initdb(internal_settings)

    mock_cluster_run.assert_called_once_with(
        [
            str(internal_settings.pg_bin / "pg_ctl"),
            "-D",
            str(internal_settings.pg_data),
            "-o",
            "-E UTF8",
            "-o",
            "--locale=en_US.utf8",
            "-o",
            "--username=postgres",
            "initdb",
        ],
        check=False,
        capture_output=True,
    )


def test_initdb_valid_bootstraps_superuser_matching_admin_user(
    mock_cluster_run, make_internal_settings
) -> None:
    """Test the superuser created by initdb is the configured admin user."""
    postgres_cluster.initdb(make_internal_settings(admin_user="custom_admin"))

    assert compare("in", "--username=custom_admin", mock_cluster_run.call_args.args[0])


def test_initdb_valid_creates_data_parent_directory(mock_cluster_run, internal_settings) -> None:
    """Test the parent of the data directory is created."""
    postgres_cluster.initdb(internal_settings)

    assert compare("is", internal_settings.pg_data.parent.is_dir(), True)  # noqa: FBT003


def test_initdb_invalid_raises_when_pg_ctl_fails(mock_cluster_run, internal_settings) -> None:
    """Test a failing pg_ctl raises PostgresClusterError with its stderr."""
    mock_cluster_run.return_value = SimpleNamespace(returncode=1, stderr=b"boom")

    with pytest.raises(postgres_cluster.PostgresClusterError, match="boom"):
        postgres_cluster.initdb(internal_settings)


def test_is_running_valid_calls_pg_ctl_status(mock_cluster_run, internal_settings) -> None:
    """Test is_running asks pg_ctl for the status of the data directory."""
    postgres_cluster.is_running(internal_settings)

    mock_cluster_run.assert_called_once_with(
        [str(internal_settings.pg_bin / "pg_ctl"), "status", "--silent", "-D", str(internal_settings.pg_data)],
        check=False,
        capture_output=True,
    )


@pytest.mark.parametrize(("returncode", "expected"), [(0, True), (1, False)])
def test_is_running_valid_reflects_return_code(mock_cluster_run, internal_settings, returncode, expected) -> None:
    """Test the server is running exactly when pg_ctl status returns 0."""
    mock_cluster_run.return_value = SimpleNamespace(returncode=returncode)

    assert compare("is", postgres_cluster.is_running(internal_settings), expected)


@pytest.mark.parametrize(("connect_ex", "expected"), [(0, True), (111, False)])
def test_port_in_use_valid_reflects_connection_result(mock_socket, connect_ex, expected) -> None:
    """Test a port is in use exactly when the TCP connection succeeds."""
    mock_socket.return_value.__enter__.return_value.connect_ex.return_value = connect_ex

    assert compare("is", postgres_cluster._port_in_use("localhost", 5432), expected)  # noqa: SLF001


def test_port_in_use_valid_probes_host_and_port(mock_socket) -> None:
    """Test the probe connects to the given host and port."""
    postgres_cluster._port_in_use("db.local", 6543)  # noqa: SLF001

    mock_socket.return_value.__enter__.return_value.connect_ex.assert_called_once_with(("db.local", 6543))


def test_port_in_use_valid_uses_short_timeout(mock_socket) -> None:
    """Test the probe does not block for long."""
    postgres_cluster._port_in_use("localhost", 5432)  # noqa: SLF001

    mock_socket.return_value.__enter__.return_value.settimeout.assert_called_once_with(0.5)


def test_find_port_owner_pid_valid_returns_listening_pid(mock_net_connections) -> None:
    """Test the pid of the listener on the port is returned."""
    mock_net_connections.return_value = [_listening(1, 10), _listening(5432, 1234)]

    assert compare("eq", postgres_cluster._find_port_owner_pid(5432), 1234)  # noqa: SLF001


@pytest.mark.parametrize(
    "connections",
    [
        pytest.param([], id="no-connection"),
        pytest.param([_listening(1, 10)], id="other-port"),
        pytest.param(
            [SimpleNamespace(laddr=SimpleNamespace(port=5432), status=psutil.CONN_ESTABLISHED, pid=7)],
            id="not-listening",
        ),
        pytest.param([SimpleNamespace(laddr=(), status=psutil.CONN_LISTEN, pid=7)], id="no-local-address"),
    ],
)
def test_find_port_owner_pid_valid_returns_none_without_listener(mock_net_connections, connections) -> None:
    """Test no pid is returned when nobody listens on the port."""
    mock_net_connections.return_value = connections

    assert compare("is", postgres_cluster._find_port_owner_pid(5432), None)  # noqa: SLF001


@pytest.mark.parametrize("error", [psutil.AccessDenied, PermissionError])
def test_find_port_owner_pid_valid_returns_none_when_listing_is_denied(mock_net_connections, error) -> None:
    """Test a denied socket listing yields no pid."""
    mock_net_connections.side_effect = error()

    assert compare("is", postgres_cluster._find_port_owner_pid(5432), None)  # noqa: SLF001


def test_start_valid_runs_pg_ctl_start(
    mock_cluster_run, mock_cluster_is_running, mock_port_in_use, internal_settings
) -> None:
    """Test start runs pg_ctl start with the log, data directory and port."""
    postgres_cluster.start(internal_settings)

    mock_cluster_run.assert_called_once_with(
        [
            str(internal_settings.pg_bin / "pg_ctl"),
            "start",
            "-l",
            str(internal_settings.log_path),
            "-D",
            str(internal_settings.pg_data),
            "--silent",
            "-w",
            "-o",
            "-p5432",
        ],
        check=False,
    )


def test_start_valid_creates_log_directory(
    mock_cluster_run, mock_cluster_is_running, mock_port_in_use, internal_settings
) -> None:
    """Test the log directory is created."""
    postgres_cluster.start(internal_settings)

    assert compare("is", internal_settings.log_path.parent.is_dir(), True)  # noqa: FBT003


def test_start_valid_includes_socket_dir_option_when_set(
    mock_cluster_run, mock_cluster_is_running, mock_port_in_use, make_internal_settings, tmp_path
) -> None:
    """Test a socket directory adds the -k option."""
    postgres_cluster.start(make_internal_settings(socket_dir=tmp_path / "run"))

    assert compare("in", f"-k{tmp_path / 'run'}", mock_cluster_run.call_args.args[0])


def test_start_valid_creates_socket_dir(
    mock_cluster_run, mock_cluster_is_running, mock_port_in_use, make_internal_settings, tmp_path
) -> None:
    """Test the socket directory is created."""
    postgres_cluster.start(make_internal_settings(socket_dir=tmp_path / "run"))

    assert compare("is", (tmp_path / "run").is_dir(), True)  # noqa: FBT003


def test_start_valid_returns_none_when_running_afterward(
    mock_cluster_run, mock_cluster_is_running, mock_port_in_use, internal_settings
) -> None:
    """Test start succeeds silently when the server is up."""
    assert compare("is", postgres_cluster.start(internal_settings), None)


@pytest.mark.parametrize(("pid", "message"), [(1234, "PID 1234"), (None, "port 5432")])
def test_start_invalid_raises_when_port_already_in_use(
    mocker, mock_cluster_run, mock_port_in_use, internal_settings, pid, message
) -> None:
    """Test an occupied port raises PostgresClusterError naming the port or its owner."""
    mock_port_in_use.return_value = True
    mocker.patch("database.postgres_cluster._find_port_owner_pid", autospec=True, return_value=pid)

    with pytest.raises(postgres_cluster.PostgresClusterError, match=message):
        postgres_cluster.start(internal_settings)


def test_start_invalid_does_not_run_pg_ctl_when_port_in_use(
    mocker, mock_cluster_run, mock_port_in_use, internal_settings
) -> None:
    """Test pg_ctl is not run when the port is occupied."""
    mock_port_in_use.return_value = True
    mocker.patch("database.postgres_cluster._find_port_owner_pid", autospec=True, return_value=None)

    with contextlib.suppress(postgres_cluster.PostgresClusterError):
        postgres_cluster.start(internal_settings)

    mock_cluster_run.assert_not_called()


def test_start_invalid_includes_log_tail_when_not_running_afterward(
    mock_cluster_run, mock_cluster_is_running, mock_port_in_use, internal_settings
) -> None:
    """Test a failed start raises PostgresClusterError with the server log tail."""
    mock_cluster_is_running.return_value = False
    internal_settings.log_path.parent.mkdir(parents=True)
    internal_settings.log_path.write_text("FATAL:  lock file already exists\n")

    with pytest.raises(postgres_cluster.PostgresClusterError, match="lock file already exists"):
        postgres_cluster.start(internal_settings)


def test_tail_log_valid_reports_missing_file(tmp_path) -> None:
    """Test a missing log file is reported."""
    log_path = tmp_path / "missing.log"

    assert compare("eq", postgres_cluster._tail_log(log_path), f"(no log file found at {log_path})")  # noqa: SLF001


def test_tail_log_valid_keeps_last_lines(tmp_path) -> None:
    """Test only the last lines are kept, behind a header counting them."""
    log_path = tmp_path / "pg.log"
    log_path.write_text("l1\nl2\nl3\nl4\n")

    assert compare(
        "eq",
        postgres_cluster._tail_log(log_path, max_lines=2),  # noqa: SLF001
        f"--- last 2 line(s) of {log_path} ---\nl3\nl4",
    )


def test_tail_log_valid_counts_short_logs(tmp_path) -> None:
    """Test the header counts the real number of lines of a short log."""
    log_path = tmp_path / "pg.log"
    log_path.write_text("l1\n")

    assert compare(
        "eq",
        postgres_cluster._tail_log(log_path),  # noqa: SLF001
        f"--- last 1 line(s) of {log_path} ---\nl1",
    )


def test_tail_log_valid_reports_unreadable_file(mocker, tmp_path) -> None:
    """Test an unreadable log file is reported with the OS error."""
    log_path = tmp_path / "pg.log"
    log_path.write_text("l1\n")
    mocker.patch.object(Path, "read_text", autospec=True, side_effect=OSError("denied"))

    assert compare(
        "eq",
        postgres_cluster._tail_log(log_path),  # noqa: SLF001
        f"(could not read log file {log_path}: denied)",
    )


def test_stop_valid_calls_pg_ctl_stop(mock_cluster_run, internal_settings) -> None:
    """Test stop runs pg_ctl stop on the data directory."""
    postgres_cluster.stop(internal_settings)

    mock_cluster_run.assert_called_once_with(
        [str(internal_settings.pg_bin / "pg_ctl"), "-D", str(internal_settings.pg_data), "--silent", "stop"],
        check=False,
    )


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


def test_ensure_running_valid_initializes_when_missing(mock_ensure_steps, internal_settings) -> None:
    """Test a missing cluster is initialized."""
    mock_ensure_steps.is_initialized.return_value = False

    postgres_cluster.ensure_running(internal_settings)

    mock_ensure_steps.initdb.assert_called_once_with(internal_settings)


def test_ensure_running_valid_does_not_initialize_existing_cluster(mock_ensure_steps, internal_settings) -> None:
    """Test an existing cluster is not initialized again."""
    postgres_cluster.ensure_running(internal_settings)

    mock_ensure_steps.initdb.assert_not_called()


def test_ensure_running_valid_starts_when_not_running(mock_ensure_steps, internal_settings) -> None:
    """Test a stopped server is started."""
    mock_ensure_steps.is_running.return_value = False

    postgres_cluster.ensure_running(internal_settings)

    mock_ensure_steps.start.assert_called_once_with(internal_settings)


def test_ensure_running_valid_does_not_start_running_server(mock_ensure_steps, internal_settings) -> None:
    """Test a running server is left alone."""
    postgres_cluster.ensure_running(internal_settings)

    mock_ensure_steps.start.assert_not_called()
