"""Tests for installer_support.kbot_commands."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from installer_support.kbot_commands import (
    convert_product_settings,
    persist_products,
    run_kbot_command,
    run_kbot_load,
    run_workarea_script,
    validate_license,
)


class TestRunWorkareaScript:
    """Tests for run_workarea_script."""

    def test_runworkareascript_valid_invokes_bin_script_with_args(self, tmp_path: Path) -> None:
        with patch(
            "installer_support.kbot_commands.subprocess.run",
            return_value=MagicMock(returncode=0),
        ) as mock_run:
            run_workarea_script(tmp_path, "dump_db.sh", "-f", "/tmp/x.sql")

        mock_run.assert_called_once_with([str(tmp_path / "bin" / "dump_db.sh"), "-f", "/tmp/x.sql"], check=False)

    def test_runworkareascript_invalid_raises_with_exit_code(self, tmp_path: Path) -> None:
        with (
            patch(
                "installer_support.kbot_commands.subprocess.run",
                return_value=MagicMock(returncode=2),
            ),
            pytest.raises(RuntimeError, match=r"upgrade_db\.sh' failed \(exit 2\)"),
        ):
            run_workarea_script(tmp_path, "upgrade_db.sh")


class TestRunKbotCommand:
    """Tests for run_kbot_command."""

    def test_runkbotcommand_valid_invokes_kbot_sh_with_the_given_subcommand(self, tmp_path: Path) -> None:
        with patch(
            "installer_support.kbot_commands.subprocess.run",
            return_value=MagicMock(returncode=0),
        ) as mock_run:
            run_kbot_command(tmp_path, "load")

        mock_run.assert_called_once_with([str(tmp_path / "bin" / "kbot.sh"), "load"], check=False)

    def test_runkbotcommand_invalid_raises_when_command_fails(self, tmp_path: Path) -> None:
        with (
            patch(
                "installer_support.kbot_commands.subprocess.run",
                return_value=MagicMock(returncode=1),
            ),
            pytest.raises(RuntimeError, match="learn"),
        ):
            run_kbot_command(tmp_path, "learn")


def _write_python_sh(workarea_path: Path, *, output: str, exit_code: int) -> None:
    """Write a stand-in 'bin/python.sh' printing `output` and exiting with `exit_code`."""
    python_sh = workarea_path / "bin" / "python.sh"
    python_sh.parent.mkdir(parents=True)
    python_sh.write_text(f"#!/bin/sh\necho '{output}'\nexit {exit_code}\n")
    python_sh.chmod(0o755)


class TestValidateLicense:
    """Tests for validate_license."""

    def test_validatelicense_valid_returns(self, tmp_path: Path) -> None:
        _write_python_sh(tmp_path, output="Valid LICENSE", exit_code=0)

        validate_license(tmp_path)

    def test_validatelicense_invalid_raises_with_checker_reason(self, tmp_path: Path) -> None:
        _write_python_sh(tmp_path, output="ERROR : LICENSE is expired.", exit_code=1)

        with pytest.raises(RuntimeError, match=r"var/license\.key.*LICENSE is expired"):
            validate_license(tmp_path)


class TestRunKbotLoad:
    """Tests for run_kbot_load."""

    def test_runkbotload_valid_forwards_options_to_core_sh_load(self, tmp_path: Path) -> None:
        """'core.sh load' is used: unlike 'kbot.sh load', it forwards the options to Load.py."""
        with patch(
            "installer_support.kbot_commands.subprocess.run",
            return_value=MagicMock(returncode=0),
        ) as mock_run:
            run_kbot_load(tmp_path, "--profiles", "--products", "jira")

        mock_run.assert_called_once_with(
            [str(tmp_path / "bin" / "core.sh"), "load", "--profiles", "--products", "jira"], check=False
        )

    def test_runkbotload_invalid_raises_when_command_fails(self, tmp_path: Path) -> None:
        """A non-zero exit status is reported as an error."""
        with (
            patch(
                "installer_support.kbot_commands.subprocess.run",
                return_value=MagicMock(returncode=1),
            ),
            pytest.raises(RuntimeError, match="load --profiles"),
        ):
            run_kbot_load(tmp_path, "--profiles")


class TestPersistProducts:
    """Tests for persist_products."""

    def test_persistproducts_valid_persists_the_product_list_without_loading(self, tmp_path: Path) -> None:
        with patch(
            "installer_support.kbot_commands.subprocess.run",
            return_value=MagicMock(returncode=0),
        ) as mock_run:
            persist_products(tmp_path)

        [cmd] = mock_run.call_args.args
        assert cmd[:2] == [str(tmp_path / "bin" / "python.sh"), "-c"]
        assert "ProductList().populate()\nProductList().persist()" in cmd[2]
        assert "load_products" not in cmd[2]


class TestConvertProductSettings:
    """Tests for convert_product_settings."""

    def test_convertproductsettings_valid_runs_kbot_converter_on_the_products(self, tmp_path: Path) -> None:
        with patch(
            "installer_support.kbot_commands.subprocess.run",
            return_value=MagicMock(returncode=0),
        ) as mock_run:
            convert_product_settings(tmp_path / "work", tmp_path / "installer", ["site-a", "site-b"])

        mock_run.assert_called_once_with(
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
