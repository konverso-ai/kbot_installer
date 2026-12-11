"""Tests for interactivity.license_prompter."""

import pytest

from interactivity import license_prompter
from interactivity.license_prompter import LicensePrompter
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        pytest.param({}, (False, False), id="defaults"),
        pytest.param({"use_defaults": True, "silent": True}, (True, True), id="both"),
    ],
)
def test_init_valid_stores_flags(kwargs, expected) -> None:
    prompter = LicensePrompter(**kwargs)
    assert compare("eq", (prompter.use_defaults, prompter.silent), expected)


def test_promptlicenseagreement_valid_builds_the_base_prompter_with_the_flags(mock_base_prompter, tmp_path) -> None:
    LicensePrompter(use_defaults=True, silent=True).prompt_license_agreement(tmp_path, license_accepted=True)
    license_prompter.InteractivePrompter.assert_called_once_with(use_defaults=True, silent=True)


def test_promptlicenseagreement_valid_existing_key_is_accepted(mock_base_prompter, tmp_path) -> None:
    (tmp_path / "license.key").write_text("x", encoding="utf-8")
    assert compare("is", LicensePrompter().prompt_license_agreement(tmp_path), True)


def test_promptlicenseagreement_valid_existing_key_is_kept(mock_base_prompter, tmp_path) -> None:
    (tmp_path / "license.key").write_text("x", encoding="utf-8")
    LicensePrompter().prompt_license_agreement(tmp_path)
    assert compare("eq", (tmp_path / "license.key").read_text(encoding="utf-8"), "x")


@pytest.mark.parametrize(
    ("init", "kwargs"),
    [
        pytest.param({}, {"license_accepted": True}, id="accepted"),
        pytest.param({"use_defaults": True}, {}, id="use-defaults"),
    ],
)
def test_promptlicenseagreement_valid_preaccepted_returns_true(mock_base_prompter, tmp_path, init, kwargs) -> None:
    assert compare("is", LicensePrompter(**init).prompt_license_agreement(tmp_path, **kwargs), True)


@pytest.mark.parametrize(
    ("init", "kwargs"),
    [
        pytest.param({}, {"license_accepted": True}, id="accepted"),
        pytest.param({"use_defaults": True}, {}, id="use-defaults"),
    ],
)
def test_promptlicenseagreement_valid_preaccepted_creates_key(mock_base_prompter, tmp_path, init, kwargs) -> None:
    LicensePrompter(**init).prompt_license_agreement(tmp_path, **kwargs)
    assert compare("is", (tmp_path / "license.key").exists(), True)


def test_promptlicenseagreement_valid_preaccepted_does_not_ask(mock_base_prompter, tmp_path) -> None:
    LicensePrompter().prompt_license_agreement(tmp_path, license_accepted=True)
    mock_base_prompter.ask_yn.assert_not_called()


def test_promptlicenseagreement_valid_accepting_the_question_returns_true(
    mock_base_prompter, mock_print, stub_license_dir, tmp_path
) -> None:
    assert compare("is", LicensePrompter().prompt_license_agreement(tmp_path), True)


def test_promptlicenseagreement_valid_accepting_the_question_creates_key(
    mock_base_prompter, mock_print, stub_license_dir, tmp_path
) -> None:
    LicensePrompter().prompt_license_agreement(tmp_path)
    assert compare("is", (tmp_path / "license.key").exists(), True)


def test_promptlicenseagreement_valid_asks_the_question(
    mock_base_prompter, mock_print, stub_license_dir, tmp_path
) -> None:
    LicensePrompter().prompt_license_agreement(tmp_path)
    mock_base_prompter.ask_yn.assert_called_once_with("Do you accept the license agreement? [yes]: ", "yes")


def test_promptlicenseagreement_valid_refusing_returns_false(
    mock_base_prompter, mock_print, stub_license_dir, tmp_path
) -> None:
    mock_base_prompter.ask_yn.return_value = False
    assert compare("is", LicensePrompter().prompt_license_agreement(tmp_path), False)


def test_promptlicenseagreement_valid_refusing_creates_no_key(
    mock_base_prompter, mock_print, stub_license_dir, tmp_path
) -> None:
    mock_base_prompter.ask_yn.return_value = False
    LicensePrompter().prompt_license_agreement(tmp_path)
    assert compare("is", (tmp_path / "license.key").exists(), False)


def test_promptlicenseagreement_valid_prints_the_main_license(
    mock_base_prompter, mock_print, stub_license_dir, tmp_path
) -> None:
    (stub_license_dir.parents[2] / "LICENSE").write_text("main license", encoding="utf-8")
    LicensePrompter().prompt_license_agreement(tmp_path)
    mock_print.assert_called_once_with("main license")


def test_promptlicenseagreement_valid_prints_the_alternative_license(
    mock_base_prompter, mock_print, stub_license_dir, tmp_path
) -> None:
    (stub_license_dir / "LICENSE").write_text("alt license", encoding="utf-8")
    LicensePrompter().prompt_license_agreement(tmp_path)
    mock_print.assert_called_once_with("alt license")


def test_promptlicenseagreement_valid_without_license_file_prints_nothing(
    mock_base_prompter, mock_print, stub_license_dir, tmp_path
) -> None:
    LicensePrompter().prompt_license_agreement(tmp_path)
    mock_print.assert_not_called()


def test_promptlicenseagreement_valid_accepts_a_string_target(mock_base_prompter, tmp_path) -> None:
    LicensePrompter().prompt_license_agreement(str(tmp_path), license_accepted=True)
    assert compare("is", (tmp_path / "license.key").exists(), True)


def test_promptlicenseagreement_invalid_missing_target_directory(mock_base_prompter, tmp_path) -> None:
    with pytest.raises(FileNotFoundError):
        LicensePrompter().prompt_license_agreement(tmp_path / "missing", license_accepted=True)
