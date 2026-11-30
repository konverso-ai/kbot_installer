"""Tests for interactivity.redis_prompter."""

import pytest

from interactivity.redis_prompter import RedisPrompter
from utils.utils_for_unit_tests import compare

_SOCKET_MODULE = "interactivity.redis_prompter"


@pytest.mark.parametrize(
    ("config", "kwargs", "expected"),
    [
        pytest.param({}, {}, True, id="default-internal"),
        pytest.param({"redis_internal": False}, {}, False, id="from-config"),
        pytest.param({"redis_internal": True}, {"redis_internal": False}, False, id="explicit-false-wins"),
        pytest.param({"redis_internal": False}, {"redis_internal": True}, True, id="explicit-true-wins"),
    ],
)
def test_promptredisparameters_valid_basic_redis_internal(redis_prompter, config, kwargs, expected) -> None:
    result = redis_prompter.prompt_redis_parameters(config, basic_installation=True, **kwargs)
    assert compare("is", result["redis_internal"], expected)


@pytest.mark.parametrize(
    ("config", "kwargs", "expected"),
    [
        pytest.param({}, {}, None, id="empty"),
        pytest.param({"redis_host": "h"}, {}, "h", id="from-config"),
        pytest.param({"redis_host": "h"}, {"redis_host": "arg"}, "arg", id="argument-wins"),
    ],
)
def test_promptredisparameters_valid_basic_redis_host(redis_prompter, config, kwargs, expected) -> None:
    result = redis_prompter.prompt_redis_parameters(config, basic_installation=True, **kwargs)
    assert compare("eq", result["redis_host"], expected)


@pytest.mark.parametrize(
    ("cachedir", "expected"),
    [pytest.param("/c", "/c/redis", id="cachedir"), pytest.param(None, None, id="no-cachedir")],
)
def test_promptredisparameters_valid_basic_cache_dir(redis_prompter, cachedir, expected) -> None:
    result = redis_prompter.prompt_redis_parameters({}, basic_installation=True, cachedir=cachedir)
    assert compare("eq", result.get("redis_cache_dir"), expected)


def test_promptredisparameters_valid_basic_does_not_ask(redis_prompter) -> None:
    redis_prompter.prompt_redis_parameters({}, basic_installation=True)
    redis_prompter.ask_yn.assert_not_called()


@pytest.mark.parametrize(
    ("cachedir", "expected"),
    [pytest.param("/c", "/c/redis", id="cachedir"), pytest.param(None, None, id="no-cachedir")],
)
def test_promptredisparameters_valid_internal_cache_dir(redis_prompter, cachedir, expected) -> None:
    redis_prompter.ask_yn.return_value = True
    result = redis_prompter.prompt_redis_parameters({}, basic_installation=False, cachedir=cachedir)
    assert compare("eq", result.get("redis_cache_dir"), expected)


def test_promptredisparameters_valid_internal_does_not_ask_the_host(redis_prompter) -> None:
    redis_prompter.ask_yn.return_value = True
    redis_prompter.prompt_redis_parameters({}, basic_installation=False)
    redis_prompter.ask_input.assert_not_called()


@pytest.mark.parametrize(
    ("config", "default"),
    [pytest.param({}, "yes", id="internal-by-default"), pytest.param({"redis_internal": False}, "no", id="external")],
)
def test_promptredisparameters_valid_internal_question_default(redis_prompter, config, default) -> None:
    redis_prompter.ask_yn.return_value = True
    redis_prompter.prompt_redis_parameters(config, basic_installation=False)
    redis_prompter.ask_yn.assert_called_once_with(f"Install own Kbot Redis engine? [{default}]: ", default)


@pytest.mark.parametrize(
    ("answers", "expected"),
    [
        pytest.param(
            [False, False, False],
            {"redis_internal": False, "redis_host": "h", "redis_db_number": "2", "redis_pwd": None},
            id="plain",
        ),
        pytest.param(
            [False, True, False],
            {"redis_internal": False, "redis_host": "h", "redis_db_number": "2", "redis_pwd": "secret"},
            id="password",
        ),
    ],
)
def test_promptredisparameters_valid_external_returns_choices(redis_prompter, answers, expected) -> None:
    redis_prompter.ask_yn.side_effect = answers
    redis_prompter.ask_input.side_effect = ["h", "2"]
    redis_prompter.ask_password.return_value = "secret"
    result = redis_prompter.prompt_redis_parameters({}, basic_installation=False)
    assert compare("eq", {key: result[key] for key in expected}, expected)


@pytest.mark.parametrize(
    ("config", "default"),
    [pytest.param({}, "no", id="no-password"), pytest.param({"redis_pwd": "p"}, "yes", id="password-set")],
)
def test_promptredisparameters_valid_external_password_question_default(redis_prompter, config, default) -> None:
    redis_prompter.ask_yn.side_effect = [False, False, False]
    redis_prompter.ask_input.side_effect = ["h", "2"]
    redis_prompter.ask_password.return_value = "p"
    redis_prompter.prompt_redis_parameters(config, basic_installation=False)
    redis_prompter.ask_yn.assert_any_call(f"Is your redis db is secured with a password? [{default}]: ", default)


def test_promptredisparameters_valid_tls_generated_files(redis_prompter) -> None:
    redis_prompter.ask_yn.side_effect = [False, False, True, True]
    redis_prompter.ask_input.side_effect = ["h", "2"]
    redis_prompter.ask_port.return_value = "6380"
    redis_prompter._port_in_use.return_value = False
    result = redis_prompter.prompt_redis_parameters({}, basic_installation=False)
    assert compare(
        "eq",
        {key: result[key] for key in ("redis_tls_port", "redis_port", "generate_ssl")},
        {"redis_tls_port": "6380", "redis_port": "0", "generate_ssl": True},
    )


def test_promptredisparameters_valid_tls_given_files(redis_prompter) -> None:
    redis_prompter.ask_yn.side_effect = [False, False, True, False]
    redis_prompter.ask_input.side_effect = ["h", "2", "cert", "key", "ca"]
    redis_prompter.ask_port.return_value = "6380"
    redis_prompter._port_in_use.return_value = False
    result = redis_prompter.prompt_redis_parameters({}, basic_installation=False)
    assert compare(
        "eq",
        {key: result[key] for key in ("redis_tls_cert_file", "redis_tls_key_file", "redis_tls_ca_cert_file")},
        {"redis_tls_cert_file": "cert", "redis_tls_key_file": "key", "redis_tls_ca_cert_file": "ca"},
    )


def test_promptredisparameters_valid_tls_port_in_use_is_asked_again(redis_prompter, mock_print) -> None:
    redis_prompter.ask_yn.side_effect = [False, False, True, True]
    redis_prompter.ask_input.side_effect = ["h", "2"]
    redis_prompter.ask_port.side_effect = ["6380", "6381"]
    redis_prompter._port_in_use.side_effect = [True, False]
    result = redis_prompter.prompt_redis_parameters({}, basic_installation=False)
    assert compare("eq", result["redis_tls_port"], "6381")


def test_promptredisparameters_valid_tls_port_in_use_is_reported(redis_prompter, mock_print) -> None:
    redis_prompter.ask_yn.side_effect = [False, False, True, True]
    redis_prompter.ask_input.side_effect = ["h", "2"]
    redis_prompter.ask_port.side_effect = ["6380", "6381"]
    redis_prompter._port_in_use.side_effect = [True, False]
    redis_prompter.prompt_redis_parameters({}, basic_installation=False)
    mock_print.assert_called_once_with("Port 6380 already in use now, please specify another port.")


@pytest.mark.parametrize(
    ("config", "default"),
    [
        pytest.param({}, "yes", id="no-files"),
        pytest.param({"redis_tls_cert_file": "c", "redis_tls_key_file": "k"}, "yes", id="missing-ca"),
        pytest.param(
            {"redis_tls_cert_file": "c", "redis_tls_key_file": "k", "redis_tls_ca_cert_file": "a"}, "no", id="all-files"
        ),
    ],
)
def test_promptredisparameters_valid_tls_generate_question_default(redis_prompter, config, default) -> None:
    redis_prompter.ask_yn.side_effect = [False, False, True, True]
    redis_prompter.ask_input.side_effect = ["h", "2"]
    redis_prompter.ask_port.return_value = "6380"
    redis_prompter._port_in_use.return_value = False
    redis_prompter.prompt_redis_parameters(config, basic_installation=False)
    redis_prompter.ask_yn.assert_any_call(f"Generate redis SSL files? [{default}]: ", default)


@pytest.mark.parametrize(
    ("config", "default"),
    [
        pytest.param({}, "6379", id="default"),
        pytest.param({"redis_port": "7000"}, "7000", id="redis-port"),
        pytest.param({"redis_port": "7000", "redis_tls_port": "7001"}, "7001", id="tls-port"),
    ],
)
def test_promptredisparameters_valid_tls_port_question_default(redis_prompter, config, default) -> None:
    redis_prompter.ask_yn.side_effect = [False, False, True, True]
    redis_prompter.ask_input.side_effect = ["h", "2"]
    redis_prompter.ask_port.return_value = "6380"
    redis_prompter._port_in_use.return_value = False
    redis_prompter.prompt_redis_parameters(config, basic_installation=False)
    redis_prompter.ask_port.assert_called_once_with("Specify the Redis port number", default, "redis")


def test_promptredispassword_valid_returns_password(redis_prompter) -> None:
    redis_prompter.ask_password.return_value = "secret"
    assert compare("eq", redis_prompter.prompt_redis_password(), "secret")


def test_promptredispassword_valid_asks_the_password(redis_prompter) -> None:
    redis_prompter.prompt_redis_password()
    redis_prompter.ask_password.assert_called_once_with("Enter password for the default 'Redis' user: ")


@pytest.mark.parametrize(
    ("code", "expected"), [pytest.param(0, True, id="open"), pytest.param(111, False, id="closed")]
)
def test_portinuse_valid_returns_connection_result(make_socket, code, expected) -> None:
    make_socket(_SOCKET_MODULE, code)
    assert compare("is", RedisPrompter()._port_in_use("6379"), expected)


def test_portinuse_valid_probes_localhost(make_socket) -> None:
    sock = make_socket(_SOCKET_MODULE, 0)
    RedisPrompter()._port_in_use("6379")
    sock.connect_ex.assert_called_once_with(("127.0.0.1", 6379))


def test_portinuse_valid_closes_the_socket(make_socket) -> None:
    sock = make_socket(_SOCKET_MODULE, 0)
    RedisPrompter()._port_in_use("6379")
    sock.close.assert_called_once_with()


def test_portinuse_invalid_non_numeric_port(make_socket) -> None:
    make_socket(_SOCKET_MODULE, 0)
    with pytest.raises(ValueError, match="invalid literal"):
        RedisPrompter()._port_in_use("abc")
