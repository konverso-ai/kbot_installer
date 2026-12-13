"""Test ratchet: the pending list may only shrink and the coverage floor may only rise.

Run in CI on a pull request::

    python -m kbot_testing.ratchet --base origin/<base branch>
"""

import argparse
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import tomllib

from kbot_testing.layout import PENDING_FILE, parse_pending

_PYPROJECT = "pyproject.toml"


def _git_show(base: str, path: str) -> str | None:
    result = subprocess.run(  # noqa: S603  # fixed git command, no shell
        ["git", "show", f"{base}:{path}"],  # noqa: S607  # git is resolved from PATH like in every CI step
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout if result.returncode == 0 else None


def _fail_under(pyproject: str | None) -> float:
    if pyproject is None:
        return 0.0
    report = tomllib.loads(pyproject).get("tool", {}).get("coverage", {}).get("report", {})
    return float(report.get("fail_under", 0))


def _read(path: Path) -> str | None:
    return path.read_text(encoding="utf-8") if path.is_file() else None


def main(argv: Sequence[str] | None = None) -> int:
    """Compare the working tree of the current directory with a base revision.

    Args:
        argv: Command-line arguments; ``sys.argv[1:]`` when None.

    Returns:
        0 when the ratchet holds, 1 when pending entries were added or ``fail_under`` was lowered.

    """
    parser = argparse.ArgumentParser(prog="python -m kbot_testing.ratchet", description=__doc__.splitlines()[0])
    parser.add_argument("--base", required=True, help="git revision to compare with, e.g. origin/release-2026.02-dev")
    args = parser.parse_args(argv)
    root = Path.cwd()
    errors = []
    base_pending = _git_show(args.base, PENDING_FILE)
    if base_pending is not None:
        added = parse_pending(_read(root / PENDING_FILE) or "") - parse_pending(base_pending)
        if added:
            errors.append(f"{PENDING_FILE}: pending entries added: {', '.join(sorted(added))}")
    base_floor = _fail_under(_git_show(args.base, _PYPROJECT))
    head_floor = _fail_under(_read(root / _PYPROJECT))
    if head_floor < base_floor:
        errors.append(f"{_PYPROJECT}: coverage fail_under lowered: {base_floor:g} -> {head_floor:g}")
    for error in errors:
        print(error, file=sys.stderr)  # noqa: T201
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
