"""Tests for installer_support.kbot_commands."""

from pathlib import Path
from typing import Any

import pytest

from installer_support.kbot_commands import (
    convert_product_settings,
    persist_products,
    run_kbot_command,
    run_kbot_load,
    run_workarea_script,
    validate_license,
)
from pytest_mock import MockerFixture
from utils.utils_for_unit_tests import compare


def test_runworkareascript_valid_invokes_bin_script_with_args(tmp_path: Path, mock_kbot_commands_run: Any) -> None:
    run_workarea_script(tmp_path, "dump_db.sh", "-f", "/tmp/x.sql")

    mock_kbot_commands_run.assert_called_once_with([str(tmp_path / "bin" / "dump_db.sh"), "-f", "/tmp/x.sql"], check=False)


@pytest.mark.parametrize("returncode", [1, 2])
def test_runworkareascript_invalid_raises_with_exit_code(
    tmp_path: Path, mock_kbot_commands_run: Any, make_completed_process: Any, returncode: int
) -> None:
    mock_kbot_commands_run.return_value = make_completed_process(returncode)

    with pytest.raises(RuntimeError, match=rf"upgrade_db\.sh' failed \(exit {returncode}\)"):
        run_workarea_script(tmp_path, "upgrade_db.sh")


def test_runkbotcommand_valid_runs_kbot_sh_with_the_subcommand(tmp_path: Path, mocker: MockerFixture) -> None:
    mock_script = mocker.patch("installer_support.kbot_commands.run_workarea_script", autospec=True)

    run_kbot_command(tmp_path, "load")

    mock_script.assert_called_once_with(tmp_path, "kbot.sh", "load")


@pytest.mark.parametrize(
    "options",
    [
        pytest.param((), id="no-options"),
        pytest.param(("--profiles", "--products", "jira"), id="forwarded-options"),
    ],
)
def test_runkbotload_valid_runs_core_sh_load_with_options(
    tmp_path: Path, mocker: MockerFixture, options: tuple[str, ...]
) -> None:
    mock_script = mocker.patch("installer_support.kbot_commands.run_workarea_script", autospec=True)

    run_kbot_load(tmp_path, *options)

    mock_script.assert_called_once_with(tmp_path, "core.sh", "load", *options)


def test_validatelicense_valid_runs_the_license_checker(tmp_path: Path, mock_kbot_commands_run: Any) -> None:
    validate_license(tmp_path)

    mock_kbot_commands_run.assert_called_once_with(
        [str(tmp_path / "bin" / "python.sh"), "-m", "utils.License", str(tmp_path / "var" / "license.key")],
        check=False,
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize(
    "stdout, stderr, detail",
    [
        pytest.param("ERROR : LICENSE is expired.\n", "", "LICENSE is expired", id="stdout"),
        pytest.param("", "boom\n", "boom", id="stderr"),
    ],
)
def test_validatelicense_invalid_raises_with_checker_output(
    tmp_path: Path,
    mock_kbot_commands_run: Any,
    make_completed_process: Any,
    stdout: str,
    stderr: str,
    detail: str,
) -> None:
    mock_kbot_commands_run.return_value = make_completed_process(1, stdout, stderr)

    with pytest.raises(RuntimeError, match=rf"var/license\.key.*{detail}"):
        validate_license(tmp_path)


def test_persistproducts_valid_persists_the_product_list_without_loading(tmp_path: Path, mock_kbot_commands_run: Any) -> None:
    persist_products(tmp_path)

    [cmd] = mock_kbot_commands_run.call_args.args
    assert compare("eq", (cmd[:2], "load_products" in cmd[2], "ProductList().populate()\nProductList().persist()" in cmd[2]), ([str(tmp_path / "bin" / "python.sh"), "-c"], False, True))


def test_convertproductsettings_valid_runs_kbot_converter_on_the_products(tmp_path: Path, mock_kbot_commands_run: Any) -> None:
    convert_product_settings(tmp_path / "work", tmp_path / "installer", ["site-a", "site-b"])

    mock_kbot_commands_run.assert_called_once_with(
        [
            str(tmp_path / "work" / "bin" / "python.sh"),
            str(tmp_path / "work" / "core" / "python" / "tools" / "extract_settings.py"),
            "--installer-root",
            str(tmp_path / "installer"),
            "site-a",
            "site-b",
        ],
        check=False,
    )
