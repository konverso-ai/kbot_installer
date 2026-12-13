"""Fixtures for the installer_support integration tests."""

from collections.abc import Callable
from pathlib import Path

import pytest


# --- kbot_commands ---
@pytest.fixture
def make_python_sh(tmp_path: Path) -> Callable[[str, int], None]:
    """Return a factory writing a stand-in ``bin/python.sh`` in the test's workarea.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``make_python_sh(output, exit_code)`` writes an executable script printing ``output`` and
        exiting with ``exit_code``.
    Not exercised: the real kbot license checker.
    Scope: function.
    """

    def _make(output: str, exit_code: int) -> None:
        python_sh = tmp_path / "bin" / "python.sh"
        python_sh.parent.mkdir(parents=True)
        python_sh.write_text(f"#!/bin/sh\necho '{output}'\nexit {exit_code}\n")
        python_sh.chmod(0o755)

    return _make
