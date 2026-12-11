"""Tests for interactivity.base."""

import pytest

from interactivity.base import InteractivePrompter
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        pytest.param({}, (False, False), id="defaults"),
        pytest.param({"use_defaults": True}, (True, False), id="use-defaults"),
        pytest.param({"silent": True}, (False, True), id="silent"),
        pytest.param({"use_defaults": True, "silent": True}, (True, True), id="both"),
    ],
)
def test_init_valid_stores_flags(kwargs, expected) -> None:
    prompter = InteractivePrompter(**kwargs)
    assert compare("eq", (prompter.use_defaults, prompter.silent), expected)


@pytest.mark.parametrize(
    ("answers", "default", "expected"),
    [
        pytest.param(["y"], "y", True, id="y"),
        pytest.param([" YES "], "y", True, id="yes-stripped-lowercased"),
        pytest.param(["n"], "y", False, id="n"),
        pytest.param(["No"], "y", False, id="no"),
        pytest.param([""], "y", True, id="empty-default-y"),
        pytest.param([""], "n", False, id="empty-default-n"),
        pytest.param(["maybe", "n"], "y", False, id="retry-after-bad-answer"),
    ],
)
def test_askyn_valid_returns_answer(mock_input, mock_print, answers, default, expected) -> None:
    mock_input.side_effect = answers
    assert compare("eq", InteractivePrompter().ask_yn("Q?", default), expected)


def test_askyn_valid_asks_the_question(mock_input) -> None:
    mock_input.return_value = "y"
    InteractivePrompter().ask_yn("Continue? ")
    mock_input.assert_called_once_with("Continue? ")


def test_askyn_valid_reports_a_bad_answer(mock_input, mock_print) -> None:
    mock_input.side_effect = ["maybe", "y"]
    InteractivePrompter().ask_yn("Q?")
    mock_print.assert_called_once_with('Answer either "y" or "n".')


@pytest.mark.parametrize(("default", "expected"), [("y", True), ("yes", True), ("n", False), ("no", False)])
def test_askyn_valid_use_defaults_returns_default(mock_input, default, expected) -> None:
    assert compare("eq", InteractivePrompter(use_defaults=True).ask_yn("Q?", default), expected)


def test_askyn_valid_use_defaults_does_not_prompt(mock_input) -> None:
    InteractivePrompter(use_defaults=True).ask_yn("Q?")
    mock_input.assert_not_called()


@pytest.mark.parametrize(
    ("answers", "kwargs", "expected"),
    [
        pytest.param(["8080"], {}, "8080", id="typed"),
        pytest.param([""], {}, "8000", id="empty-uses-default"),
        pytest.param(["abc", "8080"], {}, "8080", id="not-a-number"),
        pytest.param(["80", "8080"], {}, "8080", id="below-1024"),
        pytest.param(["70000", "8080"], {}, "8080", id="above-65535"),
        pytest.param(["80"], {"limit": False}, "80", id="below-1024-unlimited"),
        pytest.param(["70000"], {"limit": False}, "70000", id="above-65535-unlimited"),
        pytest.param(["8443", "9000"], {"ptype": "http", "https_port": "8443"}, "9000", id="http-equals-https"),
        pytest.param(["8080", "9000"], {"ptype": "https", "http_port": "8080"}, "9000", id="https-equals-http"),
        pytest.param(["8443"], {"ptype": "db", "https_port": "8443"}, "8443", id="db-may-equal-https"),
    ],
)
def test_askport_valid_returns_port(mock_input, mock_print, answers, kwargs, expected) -> None:
    mock_input.side_effect = answers
    kwargs = {"ptype": "db", **kwargs}
    assert compare("eq", InteractivePrompter().ask_port("Port", "8000", **kwargs), expected)


@pytest.mark.parametrize(
    ("answers", "message"),
    [
        pytest.param(["abc", "8080"], "Wrong port number", id="not-a-number"),
        pytest.param(["80", "8080"], "Do not use port number below 1024 as it requires root privileges", id="low"),
        pytest.param(["70000", "8080"], "Max port number is 65535.", id="high"),
    ],
)
def test_askport_valid_reports_a_bad_port(mock_input, mock_print, answers, message) -> None:
    mock_input.side_effect = answers
    InteractivePrompter().ask_port("Port", "8000", "db")
    mock_print.assert_any_call(message)


def test_askport_valid_reports_equal_http_and_https_ports(mock_input, mock_print) -> None:
    mock_input.side_effect = ["8443", "9000"]
    InteractivePrompter().ask_port("Port", "8000", "http", https_port="8443")
    mock_print.assert_any_call("HTTP and HTTPS ports could not be the same")


def test_askport_valid_shows_the_default(mock_input) -> None:
    mock_input.return_value = "8080"
    InteractivePrompter().ask_port("Port", "8000", "db")
    mock_input.assert_called_once_with("Port [8000]: ")


@pytest.mark.parametrize(
    ("use_defaults", "answer", "default", "expected"),
    [
        pytest.param(False, "  typed ", "d", "typed", id="typed-stripped"),
        pytest.param(False, "", "d", "d", id="empty-uses-default"),
        pytest.param(False, "", "", "", id="empty-no-default"),
        pytest.param(True, "typed", "d", "d", id="use-defaults"),
        pytest.param(True, "typed", "", "typed", id="use-defaults-without-default-prompts"),
    ],
)
def test_askinput_valid_returns_value(mock_input, use_defaults, answer, default, expected) -> None:
    mock_input.return_value = answer
    assert compare("eq", InteractivePrompter(use_defaults=use_defaults).ask_input("Q", default), expected)


def test_askinput_valid_use_defaults_does_not_prompt(mock_input) -> None:
    InteractivePrompter(use_defaults=True).ask_input("Q", "d")
    mock_input.assert_not_called()


@pytest.mark.parametrize(
    ("answers", "expected"),
    [
        pytest.param(["pw", "pw"], "pw", id="confirmed"),
        pytest.param(["", "pw", "pw"], "pw", id="empty-is-asked-again"),
        pytest.param(["a", "b", "c", "c"], "c", id="mismatch-is-asked-again"),
    ],
)
def test_askpassword_valid_interactive_returns_password(
    mock_stdin, mock_getpass, mock_print, answers, expected
) -> None:
    mock_stdin.isatty.return_value = True
    mock_getpass.getpass.side_effect = answers
    assert compare("eq", InteractivePrompter().ask_password("Enter: "), expected)


def test_askpassword_valid_interactive_confirmation_prompt(mock_stdin, mock_getpass) -> None:
    mock_stdin.isatty.return_value = True
    mock_getpass.getpass.side_effect = ["pw", "pw"]
    InteractivePrompter().ask_password("Enter a password: ")
    mock_getpass.getpass.assert_called_with("Confirm a password: ")


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        pytest.param(["pw\n", "pw\n"], "pw", id="confirmed"),
        pytest.param(["\n", "pw\n", "pw\n"], "pw", id="empty-is-asked-again"),
        pytest.param(["a\n", "b\n", "c\n", "c\n"], "c", id="mismatch-is-asked-again"),
    ],
)
def test_askpassword_valid_piped_returns_password(mock_stdin, mock_print, lines, expected) -> None:
    mock_stdin.readline.side_effect = lines
    assert compare("eq", InteractivePrompter().ask_password("Enter: "), expected)


def test_askpassword_valid_piped_prints_the_prompts(mock_stdin, mock_print) -> None:
    mock_stdin.readline.side_effect = ["pw\n", "pw\n"]
    InteractivePrompter().ask_password("Enter: ")
    mock_print.assert_any_call("Confirm: ")


def test_askpassword_valid_mismatch_is_reported(mock_stdin, mock_print) -> None:
    mock_stdin.readline.side_effect = ["a\n", "b\n", "c\n", "c\n"]
    InteractivePrompter().ask_password("Enter: ")
    mock_print.assert_any_call("Passwords are not the same")


def test_askpassword_valid_default_is_returned(mock_stdin, mock_getpass) -> None:
    assert compare("eq", InteractivePrompter().ask_password("Enter: ", default="dflt"), "dflt")


def test_askpassword_valid_default_does_not_prompt(mock_stdin, mock_getpass) -> None:
    InteractivePrompter().ask_password("Enter: ", default="dflt")
    mock_stdin.readline.assert_not_called()


def test_askpassword_valid_without_confirmation_reads_once(mock_stdin, mock_print) -> None:
    mock_stdin.readline.side_effect = ["pw\n"]
    assert compare("eq", InteractivePrompter().ask_password("Enter: ", confirm=False), "pw")


def test_askpassword_valid_weak_password_is_asked_again(mock_stdin, mock_print, make_validator) -> None:
    mock_stdin.readline.side_effect = ["weak\n", "strong\n", "strong\n"]
    assert compare("eq", InteractivePrompter().ask_password("Enter: ", validator=make_validator(False, True)), "strong")


def test_askpassword_valid_weak_password_is_reported(mock_stdin, mock_print, make_validator) -> None:
    mock_stdin.readline.side_effect = ["weak\n", "strong\n", "strong\n"]
    InteractivePrompter().ask_password("Enter: ", validator=make_validator(False, True))
    mock_print.assert_any_call("This password is not strong enough")
