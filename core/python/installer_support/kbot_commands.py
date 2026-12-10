"""Run workarea 'bin/' scripts ('kbot.sh' subcommands, DB upgrade scripts), the data load and the license check."""

import subprocess
from collections.abc import Iterable
from pathlib import Path

from utils.Logger import logger

log = logger.get_package_logger("installer_support")


def run_workarea_script(workarea_path: Path, script: str, *args: str) -> None:
    """Run a script of the workarea's 'bin/' directory.

    The workarea scripts source their own 'env.sh', which sets up the runtime
    environment (database, paths) before doing their work.

    Args:
        workarea_path: Workarea directory holding 'bin/<script>'.
        script: Script file name (e.g. 'upgrade_db.sh').
        *args: Arguments passed to the script.

    Raises:
        RuntimeError: If the script exits with a non-zero status.

    """
    cmd = [str(workarea_path / "bin" / script), *args]
    log.info("Running '%s'...", " ".join(cmd))
    result = subprocess.run(cmd, check=False)  # noqa: S603
    if result.returncode:
        msg = f"'{' '.join(cmd)}' failed (exit {result.returncode})."
        raise RuntimeError(msg)


def run_kbot_command(workarea_path: Path, command: str) -> None:
    """Run a 'kbot.sh' subcommand against a workarea.

    Reuses the installed workarea's own 'bin/kbot.sh' wrapper, which sources its
    'env.sh' and sets up the runtime environment before running the subcommand
    (mirrors the legacy 'setup_workarea._LoadAndLearn', which shelled out to the
    same script for its 'load' and 'learn' steps).

    Args:
        workarea_path: Workarea directory holding 'bin/kbot.sh'.
        command: Subcommand to run (e.g. 'load', 'learn').

    Raises:
        RuntimeError: If the command exits with a non-zero status.

    """
    run_workarea_script(workarea_path, "kbot.sh", command)


def validate_license(workarea_path: Path) -> None:
    """Validate the workarea's 'var/license.key' with kbot's own license checker.

    Runs 'bin/python.sh -m utils.License <work>/var/license.key': kbot's
    'utils.License' module checks the host, end date and signed key of the
    license the workarea rules link from the products' 'conf/license.key', so
    an invalid license fails the install instead of the first kbot start
    (mirrors the legacy 'setup_workarea._ValidateLicense').

    Args:
        workarea_path: Workarea directory holding 'bin/python.sh'.

    Raises:
        RuntimeError: If the license is missing or invalid.

    """
    python_sh = workarea_path / "bin" / "python.sh"
    license_key = workarea_path / "var" / "license.key"
    log.info("Validating license '%s'...", license_key)
    result = subprocess.run(  # noqa: S603
        [str(python_sh), "-m", "utils.License", str(license_key)],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        detail = (result.stdout + result.stderr).strip()
        msg = f"Invalid license '{license_key}': {detail}"
        raise RuntimeError(msg)


def run_kbot_load(workarea_path: Path, *options: str) -> None:
    """Load data from the products' configuration files into the workarea's database.

    Runs 'bin/core.sh load <options>': unlike 'kbot.sh load', 'core.sh' forwards
    its arguments to 'Load.py' (e.g. '--profiles' restricts the load to the
    identity and access management data, '--products' to some products).
    Without options, everything is loaded, like 'kbot.sh load'.

    Args:
        workarea_path: Workarea directory holding 'bin/core.sh'.
        *options: 'Load.py' command-line options.

    Raises:
        RuntimeError: If the command exits with a non-zero status.

    """
    run_workarea_script(workarea_path, "core.sh", "load", *options)


# Same steps as kbot's 'Load._init_loading', without loading any object ('import Bot' avoids a circular import).
_PERSIST_PRODUCTS = (
    "import Bot\n"
    "from common.Product import ProductList\n"
    "from utils.settings.base import Settings\n"
    "Settings().Load()\n"
    "ProductList().populate()\n"
    "ProductList().persist()\n"
)


def persist_products(workarea_path: Path) -> None:
    """Record the workarea's products and their versions in the 'products' table, without loading any data.

    'upgrade_patch.sh' and 'bin/upgrade.sh' read the installed versions from
    this table, which only 'kbot.sh load' refreshes otherwise: without it, the
    upgrade patches would be applied again.

    Args:
        workarea_path: Workarea directory holding 'bin/python.sh'.

    Raises:
        RuntimeError: If the command exits with a non-zero status.

    """
    run_workarea_script(workarea_path, "python.sh", "-c", _PERSIST_PRODUCTS)


def convert_product_settings(workarea_path: Path, installer_path: Path, products: Iterable[str]) -> None:
    """Convert the 'conf/kbot.conf' of products into the 'conf/kbot.json' kbot reads from 2026.01 on.

    Runs kbot's own converter ('core/python/tools/extract_settings.py'), which
    types each value from its variable definition and keeps the variables
    without one as plain values.

    Args:
        workarea_path: Workarea directory holding 'bin/python.sh' and the converter.
        installer_path: Installer directory holding the products.
        products: Names of the products to convert.

    Raises:
        RuntimeError: If the command exits with a non-zero status.

    """
    converter = workarea_path / "core" / "python" / "tools" / "extract_settings.py"
    run_workarea_script(workarea_path, "python.sh", str(converter), "--installer-root", str(installer_path), *products)
