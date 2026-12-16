"""Tests for interactivity.database_prompter."""

from pathlib import Path

import pytest

from interactivity.database_prompter import DatabasePrompter
from utils.utils_for_unit_tests import compare

_MODULE = "interactivity.database_prompter"


@pytest.mark.parametrize("host", ["localhost", "db-1.example.com", "db_1", "::1", "10.0.0.1"])
def test_validatedbhost_valid_accepts_hostname(host) -> None:
    assert compare("eq", DatabasePrompter()._validate_db_host(host), host)


def test_validatedbhost_valid_strips_whitespace() -> None:
    assert compare("eq", DatabasePrompter()._validate_db_host("  localhost "), "localhost")


@pytest.mark.parametrize(
    "host",
    [
        pytest.param("bad host", id="space"),
        pytest.param("a;rm", id="semicolon"),
        pytest.param("", id="empty"),
        pytest.param("a" * 256, id="too-long"),
    ],
)
def test_validatedbhost_invalid_rejects_hostname(host) -> None:
    with pytest.raises(ValueError, match="(?i)host"):
        DatabasePrompter()._validate_db_host(host)


@pytest.mark.parametrize("port", ["1", "5432", "65535"])
def test_validatedbport_valid_accepts_port(port) -> None:
    assert compare("eq", DatabasePrompter()._validate_db_port(port), port)


@pytest.mark.parametrize(
    "port",
    [
        pytest.param("abc", id="not-numeric"),
        pytest.param("", id="empty"),
        pytest.param("0", id="below-range"),
        pytest.param("65536", id="above-range"),
    ],
)
def test_validatedbport_invalid_rejects_port(port) -> None:
    with pytest.raises(ValueError, match="Invalid port"):
        DatabasePrompter()._validate_db_port(port)


@pytest.mark.parametrize("identifier", ["kbot", "_db", "Db_1"])
def test_validatedbidentifier_valid_accepts_identifier(identifier) -> None:
    assert compare("eq", DatabasePrompter()._validate_db_identifier(identifier, "username"), identifier)


def test_validatedbidentifier_valid_strips_whitespace() -> None:
    assert compare("eq", DatabasePrompter()._validate_db_identifier(" kbot ", "username"), "kbot")


@pytest.mark.parametrize(
    ("identifier", "message"),
    [
        pytest.param("1db", "Invalid database name", id="starts-with-digit"),
        pytest.param("a-b", "Invalid database name", id="dash"),
        pytest.param("a$b", "Invalid database name", id="dollar"),
        pytest.param("", "Invalid database name", id="empty"),
        pytest.param("a" * 64, "Database name too long", id="too-long"),
    ],
)
def test_validatedbidentifier_invalid_rejects_identifier(identifier, message) -> None:
    with pytest.raises(ValueError, match=message):
        DatabasePrompter()._validate_db_identifier(identifier, "database name")


def test_testexternaldatabaseconnection_valid_missing_psql_returns_false(
    tmp_path, monkeypatch, mock_print, db_params
) -> None:
    monkeypatch.setenv("PG_DIR", str(tmp_path))
    assert compare("is", DatabasePrompter()._test_external_database_connection(db_params), False)


def test_testexternaldatabaseconnection_valid_missing_psql_is_reported(
    tmp_path, monkeypatch, mock_print, db_params
) -> None:
    monkeypatch.setenv("PG_DIR", str(tmp_path))
    DatabasePrompter()._test_external_database_connection(db_params)
    mock_print.assert_called_once_with(
        f"Error: psql executable not found at {(tmp_path / 'bin' / 'psql').resolve()}. "
        "Please check PG_DIR environment variable."
    )


@pytest.mark.parametrize(
    "override",
    [
        pytest.param({"db_host": "bad host"}, id="host"),
        pytest.param({"db_port": "abc"}, id="port"),
        pytest.param({"db_name": "1db"}, id="name"),
        pytest.param({"db_user": "a;b"}, id="user"),
    ],
)
def test_testexternaldatabaseconnection_valid_invalid_parameter_returns_false(
    pg_dir, mock_psql_run, mock_print, db_params, override
) -> None:
    assert compare("is", DatabasePrompter()._test_external_database_connection({**db_params, **override}), False)


def test_testexternaldatabaseconnection_valid_invalid_parameter_does_not_run_psql(
    pg_dir, mock_psql_run, mock_print, db_params
) -> None:
    DatabasePrompter()._test_external_database_connection({**db_params, "db_host": "bad host"})
    mock_psql_run.assert_not_called()


def test_testexternaldatabaseconnection_valid_invalid_parameter_is_reported(
    pg_dir, mock_psql_run, mock_print, db_params
) -> None:
    DatabasePrompter()._test_external_database_connection({**db_params, "db_port": "abc"})
    mock_print.assert_called_once_with("Validation error: Invalid port: abc. Port must be numeric.")


@pytest.mark.parametrize(
    ("code", "expected"), [pytest.param(0, True, id="success"), pytest.param(2, False, id="failure")]
)
def test_testexternaldatabaseconnection_valid_returns_psql_result(
    pg_dir, mock_psql_run, db_params, code, expected
) -> None:
    mock_psql_run.return_value.returncode = code
    assert compare("is", DatabasePrompter()._test_external_database_connection(db_params), expected)


def test_testexternaldatabaseconnection_valid_runs_psql(pg_dir, mock_psql_run, db_params, mocker) -> None:
    DatabasePrompter()._test_external_database_connection(db_params)
    mock_psql_run.assert_called_once_with(
        [
            str((Path(pg_dir) / "bin" / "psql").resolve()),
            "-h",
            "localhost",
            "-p",
            "5432",
            "-d",
            "kbot_db",
            "-U",
            "kbot_user",
            "-c",
            "select 1",
        ],
        env=mocker.ANY,
        stdout=-3,
        stderr=-3,
        check=False,
    )


def test_testexternaldatabaseconnection_valid_passes_the_password_by_environment(
    pg_dir, mock_psql_run, db_params
) -> None:
    DatabasePrompter()._test_external_database_connection(db_params)
    assert compare("eq", mock_psql_run.call_args.kwargs["env"]["PGPASSWORD"], "pw")


def test_testexternaldatabaseconnection_invalid_missing_pg_dir(monkeypatch, db_params) -> None:
    monkeypatch.delenv("PG_DIR", raising=False)
    with pytest.raises(KeyError):
        DatabasePrompter()._test_external_database_connection(db_params)


@pytest.mark.parametrize(
    ("config", "kwargs", "expected"),
    [
        pytest.param(
            {},
            {},
            {
                "db_internal": True,
                "db_host": "localhost",
                "db_port": "5432",
                "db_name": "kbot_db",
                "db_user": "kbot_db_user",
                "db_password": "kbot_db_pwd",
            },
            id="defaults",
        ),
        pytest.param(
            {"db_host": "h", "db_port": "1", "db_name": "n", "db_user": "u", "db_password": "p"},
            {},
            {"db_internal": True, "db_host": "h", "db_port": "1", "db_name": "n", "db_user": "u", "db_password": "p"},
            id="from-config",
        ),
        pytest.param(
            {"db_host": "h"},
            {"db_host": "arg", "db_port": "2", "db_name": "an", "db_user": "au", "db_password": "ap"},
            {
                "db_internal": True,
                "db_host": "arg",
                "db_port": "2",
                "db_name": "an",
                "db_user": "au",
                "db_password": "ap",
            },
            id="arguments-win",
        ),
    ],
)
def test_promptdatabaseparameters_valid_basic_returns_values(db_prompter, config, kwargs, expected) -> None:
    assert compare("eq", db_prompter.prompt_database_parameters(config, basic_installation=True, **kwargs), expected)


def test_promptdatabaseparameters_valid_basic_does_not_ask(db_prompter) -> None:
    db_prompter.prompt_database_parameters({}, basic_installation=True)
    db_prompter.ask_yn.assert_not_called()


def test_promptdatabaseparameters_valid_internal_returns_answers(db_prompter) -> None:
    db_prompter.ask_yn.return_value = True
    db_prompter.ask_port.return_value = "5433"
    db_prompter._port_in_use.return_value = False
    db_prompter.ask_input.side_effect = ["name", "user", "pwd"]
    assert compare(
        "eq",
        db_prompter.prompt_database_parameters({}, basic_installation=False),
        {
            "db_internal": True,
            "db_host": "localhost",
            "db_port": "5433",
            "db_name": "name",
            "db_user": "user",
            "db_password": "pwd",
        },
    )


def test_promptdatabaseparameters_valid_internal_does_not_ask_the_host(db_prompter) -> None:
    db_prompter.ask_yn.return_value = True
    db_prompter.ask_port.return_value = "5433"
    db_prompter._port_in_use.return_value = False
    db_prompter.ask_input.side_effect = ["name", "user", "pwd"]
    db_prompter.prompt_database_parameters({}, basic_installation=False)
    assert compare("eq", db_prompter.ask_input.call_count, 3)


def test_promptdatabaseparameters_valid_internal_port_in_use_is_asked_again(db_prompter, mock_print) -> None:
    db_prompter.ask_yn.return_value = True
    db_prompter.ask_port.side_effect = ["5432", "5433"]
    db_prompter._port_in_use.side_effect = [True, False]
    db_prompter.ask_input.side_effect = ["name", "user", "pwd"]
    assert compare("eq", db_prompter.prompt_database_parameters({}, basic_installation=False)["db_port"], "5433")


def test_promptdatabaseparameters_valid_internal_port_in_use_is_reported(db_prompter, mock_print) -> None:
    db_prompter.ask_yn.return_value = True
    db_prompter.ask_port.side_effect = ["5432", "5433"]
    db_prompter._port_in_use.side_effect = [True, False]
    db_prompter.ask_input.side_effect = ["name", "user", "pwd"]
    db_prompter.prompt_database_parameters({}, basic_installation=False)
    mock_print.assert_called_once_with("Port 5432 already in use now, please specify another port.")


@pytest.mark.parametrize(
    ("kwargs", "default"),
    [pytest.param({}, "no", id="unknown"), pytest.param({"db_internal": True}, "yes", id="internal")],
)
def test_promptdatabaseparameters_valid_internal_question_default(db_prompter, kwargs, default) -> None:
    db_prompter.ask_yn.return_value = True
    db_prompter.ask_port.return_value = "5433"
    db_prompter._port_in_use.return_value = False
    db_prompter.prompt_database_parameters({}, basic_installation=False, **kwargs)
    db_prompter.ask_yn.assert_called_once_with(f"Install own Kbot database engine? [{default}]: ", default)


def test_promptdatabaseparameters_valid_asks_the_port(db_prompter) -> None:
    db_prompter.ask_yn.return_value = True
    db_prompter.ask_port.return_value = "5433"
    db_prompter._port_in_use.return_value = False
    db_prompter.prompt_database_parameters({}, basic_installation=False)
    db_prompter.ask_port.assert_called_once_with("Specify the database port number", "5432", "db", limit=True)


def test_promptdatabaseparameters_valid_external_returns_answers(db_prompter) -> None:
    db_prompter.ask_yn.return_value = False
    db_prompter.ask_port.return_value = "5433"
    db_prompter.ask_input.side_effect = ["h", "name", "user", "pwd"]
    db_prompter._test_external_database_connection.return_value = True
    assert compare(
        "eq",
        db_prompter.prompt_database_parameters({}, basic_installation=False),
        {
            "db_internal": False,
            "db_host": "h",
            "db_port": "5433",
            "db_name": "name",
            "db_user": "user",
            "db_password": "pwd",
        },
    )


def test_promptdatabaseparameters_valid_external_port_is_not_probed(db_prompter) -> None:
    db_prompter.ask_yn.return_value = False
    db_prompter.ask_port.return_value = "5433"
    db_prompter.ask_input.side_effect = ["h", "name", "user", "pwd"]
    db_prompter._test_external_database_connection.return_value = True
    db_prompter.prompt_database_parameters({}, basic_installation=False)
    db_prompter._port_in_use.assert_not_called()


def test_promptdatabaseparameters_valid_external_failed_connection_is_asked_again(db_prompter, mock_print) -> None:
    db_prompter.ask_yn.return_value = False
    db_prompter.ask_port.side_effect = ["5433", "5434"]
    db_prompter.ask_input.side_effect = ["h1", "n1", "u1", "p1", "h2", "n2", "u2", "p2"]
    db_prompter._test_external_database_connection.side_effect = [False, True]
    result = db_prompter.prompt_database_parameters({}, basic_installation=False)
    assert compare("eq", (result["db_host"], result["db_port"]), ("h2", "5434"))


def test_promptdatabaseparameters_valid_external_failed_connection_is_reported(db_prompter, mock_print) -> None:
    db_prompter.ask_yn.return_value = False
    db_prompter.ask_port.side_effect = ["5433", "5434"]
    db_prompter.ask_input.side_effect = ["h1", "n1", "u1", "p1", "h2", "n2", "u2", "p2"]
    db_prompter._test_external_database_connection.side_effect = [False, True]
    db_prompter.prompt_database_parameters({}, basic_installation=False)
    mock_print.assert_called_once_with("Can't connect to an external database with specified parameters!")


@pytest.mark.parametrize(
    ("config", "kwargs", "expected"),
    [
        pytest.param({}, {}, "6432", id="default"),
        pytest.param({"pgbouncer_port": "7000"}, {}, "7000", id="from-config"),
        pytest.param({"pgbouncer_port": "7000"}, {"pgbouncer_port": "7001"}, "7001", id="argument-wins"),
    ],
)
def test_promptpgbouncerparameters_valid_basic_returns_port(db_prompter, config, kwargs, expected) -> None:
    result = db_prompter.prompt_pgbouncer_parameters(config, basic_installation=True, **kwargs)
    assert compare("eq", result, {"use_pgbouncer": False, "pgbouncer_port": expected})


def test_promptpgbouncerparameters_valid_declined_returns_default_port(db_prompter) -> None:
    db_prompter.ask_yn.return_value = False
    result = db_prompter.prompt_pgbouncer_parameters({}, basic_installation=False)
    assert compare("eq", result, {"use_pgbouncer": False, "pgbouncer_port": "6432"})


def test_promptpgbouncerparameters_valid_declined_does_not_ask_the_port(db_prompter) -> None:
    db_prompter.ask_yn.return_value = False
    db_prompter.prompt_pgbouncer_parameters({}, basic_installation=False)
    db_prompter.ask_port.assert_not_called()


def test_promptpgbouncerparameters_valid_accepted_returns_asked_port(db_prompter) -> None:
    db_prompter.ask_yn.return_value = True
    db_prompter.ask_port.return_value = "7000"
    result = db_prompter.prompt_pgbouncer_parameters({}, basic_installation=False)
    assert compare("eq", result, {"use_pgbouncer": True, "pgbouncer_port": "7000"})


def test_promptpgbouncerparameters_valid_accepted_asks_the_port(db_prompter) -> None:
    db_prompter.ask_yn.return_value = True
    db_prompter.ask_port.return_value = "7000"
    db_prompter.prompt_pgbouncer_parameters({}, basic_installation=False)
    db_prompter.ask_port.assert_called_once_with("Specify the pgbouncer port number", "6432", "db")


@pytest.mark.parametrize(
    ("code", "expected"), [pytest.param(0, True, id="open"), pytest.param(111, False, id="closed")]
)
def test_portinuse_valid_returns_connection_result(make_socket, code, expected) -> None:
    make_socket(_MODULE, code)
    assert compare("is", DatabasePrompter()._port_in_use("5432"), expected)


def test_portinuse_valid_probes_localhost(make_socket) -> None:
    sock = make_socket(_MODULE, 0)
    DatabasePrompter()._port_in_use("5432")
    sock.connect_ex.assert_called_once_with(("127.0.0.1", 5432))


def test_portinuse_valid_closes_the_socket(make_socket) -> None:
    sock = make_socket(_MODULE, 0)
    DatabasePrompter()._port_in_use("5432")
    sock.close.assert_called_once_with()
