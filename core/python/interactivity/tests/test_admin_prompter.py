"""Tests for interactivity.admin_prompter."""

import pytest

from interactivity.admin_prompter import AdminPrompter
from utils.utils_for_unit_tests import compare


def test_promptadminpassword_valid_returns_password(make_prompter) -> None:
    prompter = make_prompter(AdminPrompter, "ask_password")
    prompter.ask_password.return_value = "pw"
    assert compare("eq", prompter.prompt_admin_password(), "pw")


def test_promptadminpassword_valid_returns_encrypted_password(mocker, make_prompter) -> None:
    prompter = make_prompter(AdminPrompter, "ask_password")
    prompter.ask_password.return_value = "pw"
    encrypt = mocker.create_autospec(lambda password: "", return_value="enc")
    assert compare("eq", prompter.prompt_admin_password(encrypt_fn=encrypt), "enc")


def test_promptadminpassword_valid_encrypts_the_password(mocker, make_prompter) -> None:
    prompter = make_prompter(AdminPrompter, "ask_password")
    prompter.ask_password.return_value = "pw"
    encrypt = mocker.create_autospec(lambda password: "", return_value="enc")
    prompter.prompt_admin_password(encrypt_fn=encrypt)
    encrypt.assert_called_once_with("pw")


def test_promptadminpassword_valid_asks_with_default_and_validator(mocker, make_prompter) -> None:
    prompter = make_prompter(AdminPrompter, "ask_password")
    validator = mocker.create_autospec(lambda password: True)
    prompter.prompt_admin_password(default_password="dflt", password_validator=validator)
    prompter.ask_password.assert_called_once_with(
        "Enter a password for the default 'admin' user: ", default="dflt", confirm=True, validator=validator
    )


def test_promptadminpassword_invalid_propagates_ask_failure(make_prompter) -> None:
    prompter = make_prompter(AdminPrompter, "ask_password")
    prompter.ask_password.side_effect = EOFError
    with pytest.raises(EOFError):
        prompter.prompt_admin_password()
