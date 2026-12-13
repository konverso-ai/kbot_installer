"""Shared fixtures and steps for the pytest-bdd acceptance scenarios of the PO sheets KBOT-INST-0N."""

import errno
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from cli import commands
from cli.tests.integration.bdd.environment import (
    Environment,
    env,  # noqa: F401
)
from cli.tests.integration.bdd.steps_common import *  # noqa: F403
from database.base import DbSettings
from git.versioner.dulwich_versioner import DulwichVersioner

# Traceability tags of the PO sheets: they carry no pytest behaviour.
_TRACE_TAG = re.compile(r"^(AC-|BR-|since-|until-)")


def pytest_configure(config: pytest.Config) -> None:
    """Declare the feature tags that change how a scenario runs."""
    config.addinivalue_line("markers", "manual: scenario of a PO sheet that is checked by hand")
    config.addinivalue_line("markers", "known-defect: scenario failing on a defect recorded as an open question")


def pytest_bdd_apply_tag(tag: str, function: object) -> bool | None:
    """Drop the traceability tags; other tags become markers (the default behaviour)."""
    return True if _TRACE_TAG.match(tag) else None


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Skip @manual scenarios and expect @known-defect ones (scenario or Examples tag) to fail."""
    for item in items:
        if item.get_closest_marker("manual"):
            item.add_marker(pytest.mark.skip(reason="manual scenario"))
        if item.get_closest_marker("known-defect"):
            item.add_marker(pytest.mark.xfail(strict=True, reason="open question on the PO sheet"))


# --- install_sh ---
@pytest.fixture
def install_sh_path() -> Path:
    """Provide the path of the bin/install.sh wrapper of this repository.

    Replaces: nothing.
    Kind: data.
    Behaviour: the absolute path of bin/install.sh at the repository root.
    Not exercised: running the script.
    Scope: function (cheap path computation).
    """
    return Path(__file__).resolve().parents[5] / "bin" / "install.sh"


@pytest.fixture
def install_sh_code(install_sh_path: Path) -> str:
    """Provide the code lines (no blanks, no comments) of bin/install.sh.

    Replaces: nothing.
    Kind: data.
    Behaviour: the script content without comment lines.
    Not exercised: running the script.
    Scope: function (cheap read).
    """
    lines = install_sh_path.read_text(encoding="utf-8").splitlines()
    return "\n".join(line for line in lines if line.strip() and not line.lstrip().startswith("#"))


# --- test_kbot_inst_04 ---
@pytest.fixture
def pulls() -> list[tuple[str, str]]:
    """Collect the (working copy folder, branch) of every git pull."""
    return []


@pytest.fixture
def upgrade_fakes(env: Environment, pulls: list[tuple[str, str]]) -> None:
    """Add the fakes 'upgrade' needs on top of the shared ones.

    - ``bin/dump_db.sh -f <file>`` writes the tables of the workarea's internal database as SQL.
    - git pulls are recorded.
    """

    def dump_db(argv: list[str]) -> tuple[int, str, str]:
        """Dump the workarea's internal database into the -f file."""
        cluster = env.db.clusters.get(Path(argv[0]).parent.parent / "var" / "db")
        tables = sorted({t for d in cluster.server.databases.values() for t in d.tables}) if cluster else []
        path = Path(argv[argv.index("-f") + 1])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(f"CREATE TABLE {t} (id int);\n" for t in tables) or "-- empty\n", encoding="utf-8")
        return 0, "", ""

    env.procs.on("dump_db.sh", handler=dump_db)

    def extract_settings(argv: list[str]) -> tuple[int, str, str] | None:
        """Write the 'conf/kbot.json' of each product given to kbot's settings converter."""
        if not argv[1].endswith("/core/python/tools/extract_settings.py"):
            return None
        root = Path(argv[argv.index("--installer-root") + 1])
        for name in argv[argv.index("--installer-root") + 2 :]:
            (root / name / "conf" / "kbot.json").write_text("{}", encoding="utf-8")
        return 0, "", ""

    env.procs.on("python.sh", handler=extract_settings)
    pull = DulwichVersioner.pull

    def recording_pull(self: DulwichVersioner, repository_path: str | Path, branch: str) -> object:
        """Record the pull, then pull."""
        pulls.append((env.sanitize(str(repository_path)), branch))
        return pull(self, repository_path, branch)

    env.monkeypatch.setattr(DulwichVersioner, "pull", recording_pull)


# --- test_kbot_inst_05 ---
@pytest.fixture
def workarea_scripts(env: Environment) -> None:
    """Run processes like the OS does: a missing program raises, and output not captured reaches the terminal."""

    def run(args: list[str], *a: object, **kw: object) -> subprocess.CompletedProcess[str | bytes]:
        """Stand in for ``subprocess.run`` on top of the shared process fake."""
        if not os.path.exists(args[0]):  # noqa: PTH110 - same check as the exec the real call does
            raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), str(args[0]))
        result = env.procs.run(args, *a, **kw)
        if not kw.get("capture_output") and kw.get("stdout") is None:
            out = result.stdout
            sys.stdout.write(out.decode() if isinstance(out, bytes) else out)
        return result

    env.monkeypatch.setattr(subprocess, "run", run)


# --- test_kbot_inst_06 ---
@pytest.fixture
def stored_before() -> dict[str, dict[str, str | None]]:
    """Keep the kbot users of each database (login to password hash) as the Given steps created them."""
    return {}


@pytest.fixture
def admin_settings(env: Environment) -> list[DbSettings]:
    """Record the database settings the command passes to ``set_admin_password``."""
    calls: list[DbSettings] = []
    original = commands.set_admin_password

    def spy(settings: DbSettings, password: str) -> None:
        """Record the settings, then set the password for real."""
        calls.append(settings)
        original(settings, password)

    env.monkeypatch.setattr(commands, "set_admin_password", spy)
    return calls
