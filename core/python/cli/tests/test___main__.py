"""Tests for cli.__main__ module."""

import pytest

from cli.__main__ import main


@pytest.mark.parametrize(
    ("error", "code"),
    [
        pytest.param(None, 0, id="success"),
        pytest.param(KeyboardInterrupt(), 1, id="interrupt"),
        pytest.param(RuntimeError("boom"), 1, id="error"),
    ],
)
def test_main_valid_exits_with_code(mocker, mock_exit, mock_echo, error, code) -> None:
    mocker.patch("cli.__main__.cli", autospec=True, side_effect=error)
    main()
    mock_exit.assert_called_once_with(code)


def test_main_valid_runs_cli(mocker, mock_exit) -> None:
    mock_cli = mocker.patch("cli.__main__.cli", autospec=True)
    main()
    mock_cli.assert_called_once_with()


def test_main_valid_reports_unexpected_error(mocker, mock_exit, mock_echo) -> None:
    mocker.patch("cli.__main__.cli", autospec=True, side_effect=RuntimeError("boom"))
    main()
    mock_echo.assert_called_once_with("Error: boom")


def test_main_valid_reports_interrupt(mocker, mock_exit, mock_echo) -> None:
    mocker.patch("cli.__main__.cli", autospec=True, side_effect=KeyboardInterrupt)
    main()
    mock_echo.assert_called_once_with("\nOperation cancelled by the user.")
