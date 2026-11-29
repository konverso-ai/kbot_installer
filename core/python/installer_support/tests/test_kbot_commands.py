"""Tests for installer_support.kbot_commands."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from installer_support.kbot_commands import run_kbot_command, run_kbot_load, run_workarea_script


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
