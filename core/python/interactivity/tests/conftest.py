"""Shared fixtures for the interactivity tests."""

from collections.abc import Callable
from pathlib import Path
from subprocess import CompletedProcess
from typing import Any
from unittest.mock import NonCallableMagicMock

import pytest
from pytest_mock import MockerFixture

from interactivity import license_prompter
from interactivity.base import InteractivePrompter
from interactivity.database_prompter import DatabasePrompter
from interactivity.http_prompter import HttpPrompter
from interactivity.redis_prompter import RedisPrompter


# --- base / all prompters ---
@pytest.fixture
def mock_input(mocker: MockerFixture):
    """Provide the ``input`` builtin used by the prompters.

    Replaces: builtins.input.
    Kind: mock.
    Behaviour: returns ``""`` until a test sets ``return_value`` or ``side_effect``.
    Not exercised: reading from the terminal.
    Scope: function.

    Returns:
        The autospec'd ``input``.

    """
    return mocker.patch("builtins.input", autospec=True, return_value="")


@pytest.fixture
def mock_print(mocker: MockerFixture):
    """Provide the ``print`` builtin used by the prompters.

    Replaces: builtins.print.
    Kind: mock.
    Behaviour: records the printed messages and prints nothing.
    Not exercised: writing to the terminal.
    Scope: function.

    Returns:
        The autospec'd ``print``.

    """
    return mocker.patch("builtins.print", autospec=True)


@pytest.fixture
def make_prompter(mocker: MockerFixture, mock_print) -> Callable[..., Any]:
    """Provide a factory of prompters whose named methods are mocked.

    Replaces: the named methods (``ask_yn``, ``ask_input``, ``_port_in_use``...) on the created instance; ``builtins.print``.
    Kind: mock.
    Behaviour: ``make_prompter(cls, *names)`` returns ``cls()`` with every ``names`` method replaced by
    an autospec mock whose return value or side effect the test sets.
    Not exercised: terminal input and the real port probe.
    Scope: function.

    Returns:
        The factory callable.

    """

    def factory(cls: type[InteractivePrompter], *names: str) -> Any:
        prompter = cls()
        for name in names:
            mocker.patch.object(prompter, name, autospec=True)
        return prompter

    return factory


# --- base ---
@pytest.fixture
def mock_stdin(mocker: MockerFixture) -> NonCallableMagicMock:
    """Provide a non-interactive standard input.

    Replaces: sys.stdin.
    Kind: stub.
    Behaviour: ``isatty()`` returns False; ``readline`` returns what the test sets.
    Not exercised: the real standard input.
    Scope: function.

    Returns:
        The stdin stand-in.

    """
    stdin = mocker.NonCallableMagicMock(spec_set=["isatty", "readline"])
    stdin.isatty.return_value = False
    mocker.patch("sys.stdin", new=stdin)
    return stdin


@pytest.fixture
def mock_getpass(mocker: MockerFixture):
    """Provide the ``getpass`` module used by ``InteractivePrompter``.

    Replaces: interactivity.base.getpass.
    Kind: mock.
    Behaviour: ``getpass.getpass`` returns what the test sets.
    Not exercised: the terminal password prompt.
    Scope: function.

    Returns:
        The autospec'd module.

    """
    return mocker.patch("interactivity.base.getpass", autospec=True)


@pytest.fixture
def make_validator(mocker: MockerFixture) -> Callable[..., Any]:
    """Provide a factory of password validators.

    Replaces: nothing.
    Kind: stub.
    Behaviour: ``make_validator(*answers)`` returns a validator answering ``answers`` in turn.
    Not exercised: real password strength rules.
    Scope: function.

    Returns:
        The factory callable.

    """
    return lambda *answers: mocker.create_autospec(lambda password: True, side_effect=list(answers))


# --- license_prompter ---
@pytest.fixture
def stub_license_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Provide a fake install location for ``license_prompter``.

    Replaces: interactivity.license_prompter.__file__.
    Kind: stub.
    Behaviour: the module file sits in ``<tmp>/a/b/c/d``; the main LICENSE would be in ``<tmp>/a``.
    Not exercised: the real LICENSE file of the repository.
    Scope: function.

    Returns:
        The directory holding the fake module file (the alternative LICENSE location).

    """
    module_dir = tmp_path.resolve() / "a" / "b" / "c" / "d"
    module_dir.mkdir(parents=True)
    monkeypatch.setattr(license_prompter, "__file__", str(module_dir / "license_prompter.py"))
    return module_dir


@pytest.fixture
def mock_base_prompter(mocker: MockerFixture):
    """Provide the ``InteractivePrompter`` class used by ``license_prompter``.

    Replaces: interactivity.license_prompter.InteractivePrompter.
    Kind: mock.
    Behaviour: the class returns one autospec instance whose ``ask_yn`` answers True.
    Not exercised: reading the answer from the terminal.
    Scope: function.

    Returns:
        The autospec prompter instance.

    """
    instance = mocker.create_autospec(InteractivePrompter, instance=True, spec_set=True)
    instance.ask_yn.return_value = True
    mocker.patch("interactivity.license_prompter.InteractivePrompter", autospec=True, return_value=instance)
    return instance


# --- http_prompter ---
@pytest.fixture
def http_prompter(make_prompter) -> HttpPrompter:
    """Provide a HttpPrompter whose questions are mocked.

    Replaces: HttpPrompter.ask_input, ask_yn, ask_port (on the instance).
    Kind: mock.
    Behaviour: every replaced method returns what the test sets.
    Not exercised: terminal input.
    Scope: function.

    Returns:
        The prompter instance.

    """
    return make_prompter(HttpPrompter, "ask_input", "ask_yn", "ask_port")


# --- redis_prompter ---
@pytest.fixture
def redis_prompter(make_prompter) -> RedisPrompter:
    """Provide a RedisPrompter whose questions and port probe are mocked.

    Replaces: RedisPrompter.ask_input, ask_yn, ask_port, ask_password, _port_in_use (on the instance).
    Kind: mock.
    Behaviour: every replaced method returns what the test sets.
    Not exercised: terminal input and the real port probe.
    Scope: function.

    Returns:
        The prompter instance.

    """
    return make_prompter(RedisPrompter, "ask_input", "ask_yn", "ask_port", "ask_password", "_port_in_use")


# --- redis_prompter / database_prompter ---
@pytest.fixture
def make_socket(mocker: MockerFixture) -> Callable[..., Any]:
    """Provide a factory replacing the ``socket`` module of a prompter module.

    Replaces: ``<module>.socket`` (given to the factory).
    Kind: stub.
    Behaviour: ``make_socket(module, code)`` makes ``connect_ex`` return ``code``; returns the socket instance.
    Not exercised: a real TCP connection.
    Scope: function.

    Returns:
        The factory callable.

    """

    def factory(module: str, code: int) -> Any:
        mock_module = mocker.patch(f"{module}.socket", autospec=True)
        mock_module.socket.return_value.connect_ex.return_value = code
        return mock_module.socket.return_value

    return factory


# --- database_prompter ---
@pytest.fixture
def db_prompter(make_prompter) -> DatabasePrompter:
    """Provide a DatabasePrompter whose questions and checks are mocked.

    Replaces: DatabasePrompter.ask_input, ask_yn, ask_port, _port_in_use, _test_external_database_connection (on the instance).
    Kind: mock.
    Behaviour: every replaced method returns what the test sets.
    Not exercised: terminal input and the real port probe.
    Scope: function.

    Returns:
        The prompter instance.

    """
    return make_prompter(
        DatabasePrompter, "ask_input", "ask_yn", "ask_port", "_port_in_use", "_test_external_database_connection"
    )


@pytest.fixture
def pg_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Provide a ``PG_DIR`` holding a ``bin/psql`` file.

    Replaces: the PG_DIR environment variable.
    Kind: stub.
    Behaviour: ``<tmp>/bin/psql`` exists; PG_DIR points at ``<tmp>``.
    Not exercised: a real PostgreSQL client.
    Scope: function.

    Returns:
        The PG_DIR path.

    """
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "psql").write_text("", encoding="utf-8")
    monkeypatch.setenv("PG_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture
def mock_psql_run(mocker: MockerFixture):
    """Provide ``subprocess.run`` as used by ``database_prompter``.

    Replaces: interactivity.database_prompter.subprocess.run.
    Kind: mock.
    Behaviour: returns a completed process with return code 0 unless the test sets another.
    Not exercised: running psql.
    Scope: function.

    Returns:
        The autospec'd ``run``.

    """
    return mocker.patch(
        "interactivity.database_prompter.subprocess.run",
        autospec=True,
        return_value=CompletedProcess(args=[], returncode=0),
    )


@pytest.fixture
def db_params() -> dict[str, str]:
    """Provide valid external database parameters.

    Replaces: nothing.
    Kind: data.
    Behaviour: a localhost PostgreSQL connection description.
    Not exercised: connecting.
    Scope: function.

    Returns:
        A fresh parameters dictionary.

    """
    return {
        "db_host": "localhost",
        "db_port": "5432",
        "db_name": "kbot_db",
        "db_user": "kbot_user",
        "db_password": "pw",
    }
