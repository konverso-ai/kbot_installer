"""Commandes CLI pour kbot-installer."""

import os
import shutil
from collections.abc import Callable, Collection
from datetime import datetime
from pathlib import Path

import click
import psycopg

from database.base import DatabaseBackend, DbSettings
from database.factory import build_database, create_database
from database.internal_database import InternalDatabase
from database.postgres_cluster import PostgresClusterError, major_version
from database.utils import resolve_admin_password, resolve_db_password, set_admin_password
from downloadable.bundle_downloadable import LOCAL_BUNDLE_FILE_NAME
from downloadable.factory import build_downloadable
from git.models import GitProvider
from installable.dependency_graph import DependencyGraph
from installable.factory import build_workarea
from installable.workarea_installable import KBOT_2026_01
from installer_support.installer_service import InstallerService
from installer_support.kbot_commands import (
    convert_product_settings,
    persist_products,
    run_kbot_command,
    run_kbot_load,
    run_workarea_script,
    validate_license,
)
from installer_support.logging_config import setup_logging
from installer_support.python_requirements import install_product_python_requirements
from installer_support.thirdparty_env import prepend_thirdparty_ld_library_path, resolve_pg_dir_str, resolve_pg_version
from storage.base import StorageBackendEnum
from updatable.factory import UpdatableName
from updatable.installer_updatable import InstallerUpdatable
from updatable.workarea_updatable import WorkareaUpdatable
from upgradable.errors import UpgradeError
from upgradable.installer_upgradable import InstallerUpgradable
from utils.product.product import Product
from utils.version import Version
from workarea.utils import clear_workarea, remove_installer_links

# Setup logging from configuration file
setup_logging()


_PROVIDER_CHOICES = click.Choice(
    [provider.value for provider in GitProvider],
    case_sensitive=False,
)
_STORAGE_CHOICES = click.Choice(
    [backend.value for backend in StorageBackendEnum],
    case_sensitive=False,
)
_HOW_CHOICES = click.Choice(
    [mode.value for mode in UpdatableName],
    case_sensitive=False,
)


@click.group(
    invoke_without_command=True,
    context_settings={"help_option_names": ["-h", "--help"]},
)
@click.version_option(version="0.1.0", prog_name="kbot-installer")
@click.pass_context
def cli(ctx: click.Context) -> None:
    """Kbot Installer - A tool for installing and managing kbot products.

    This CLI downloads kbot products (with their dependencies), builds and
    updates the installer and workarea directories, upgrades or uninstalls an
    installation, and manages its database (load, learn, admin password).
    """
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())
        ctx.exit()


@cli.command(name="download", short_help="Download a product or a bundle into the installer dir.")
@click.option(
    "-b",
    "--bundle",
    type=str,
    default=None,
    help="Bundle name. When set, installs products from a bundle descriptor in storage.",
)
@click.option(
    "-p",
    "--product",
    type=str,
    default=None,
    help=("Product name. Required in product mode. In bundle mode, defines the highest product level to install."),
)
@click.option(
    "-v",
    "--version",
    type=str,
    default=None,
    help=(
        "Product version to download (e.g., '2025.03-dev'). Required unless "
        "'-b/--bundle' is used, since a bundle already pins each product's version."
    ),
)
@click.option(
    "-i",
    "--installer-dir",
    type=click.Path(),
    default=lambda: str(Path.home() / "dev" / "installer"),
    help="Installer directory (default: $HOME/dev/installer)",
)
@click.option(
    "-r",
    "--no-rec",
    is_flag=True,
    default=False,
    help="Skip installing product dependencies (default: False)",
)
@click.option(
    "--provider",
    type=_PROVIDER_CHOICES,
    multiple=True,
    help=("Specify which providers to use for installation. If not specified, all providers will be tried in order."),
)
@click.option(
    "--storage",
    type=_STORAGE_CHOICES,
    default=StorageBackendEnum.AZURE.value,
    show_default=True,
    help="Storage backend to use when the storage provider is selected.",
)
@click.option(
    "-V",
    "--verbose",
    is_flag=True,
    default=False,
    help="Show detailed output (skipped products, provider download details).",
)
def download(
    installer_dir: str,
    version: str | None,
    product: str | None,
    bundle: str | None,
    *,
    no_rec: bool = False,
    provider: tuple[str, ...] = (),
    storage: str = StorageBackendEnum.AZURE.value,
    verbose: bool = False,
) -> None:
    """Download kbot products from a product version or a bundle descriptor.

    Without '-b', downloads the specified product at the given version.
    With '-b', downloads products pinned in the bundle descriptor from storage.
    '-p' is then required and defines the highest product level to install.

    By default, dependencies are downloaded unless '--no-rec' is used.

    \b
    Examples:
        kbot-installer download -v 2025.03 -p jira
        kbot-installer download -v dev -p jira --no-rec
        kbot-installer download -i /custom/path -v master -p ithd
        kbot-installer download -v 2025.03 -p jira --provider github --provider bitbucket
        kbot-installer download -v dev -p kbot-latest-dev --provider storage --storage s3
        kbot-installer download -b ev-basic-2025.03.0016 -p kbot -i ~/dev/installer
        kbot-installer download -b ev-basic-2025.03.0016 -p kbot --storage s3

    """
    if not product:
        msg = (
            "Option '-p/--product' is required when installing from a bundle."
            if bundle
            else "Option '-p/--product' is required when installing a product."
        )
        raise click.UsageError(msg)

    if not bundle and not version:
        msg = "Option '-v/--version' is required when downloading a product without '-b/--bundle'."
        raise click.UsageError(msg)

    try:
        storage_backend = StorageBackendEnum(storage)
        installer_path = Path(installer_dir)

        downloadable = build_downloadable(
            product=product,
            version=version,
            bundle=bundle,
            installer_path=installer_path,
            provider=provider,
            storage_backend=storage_backend,
            include_dependencies=not no_rec,
            verbose=verbose,
        )
        downloadable.download(installer_path)

    except click.UsageError:
        raise
    except Exception as e:
        click.echo(f"Error installing product: {e}", err=True)
        raise click.Abort from e


def _resolve_pg_dir(installer_path: Path) -> Path:
    """Resolve PG_DIR, or raise a usage error.

    Used to locate the ``psql`` client needed to apply schema/upgrade files
    (and, for an internal cluster, the ``pg_ctl``/``initdb`` binaries too),
    regardless of whether the target database is internal or external.

    Args:
        installer_path: Installer directory holding the downloaded products.

    Returns:
        The resolved PG_DIR path.

    Raises:
        click.UsageError: If PG_DIR cannot be resolved from the environment
            or the downloaded 3rdparty product.

    """
    pg_dir_str = os.environ.get("PG_DIR") or resolve_pg_dir_str(installer_path)
    if not pg_dir_str:
        msg = (
            "Unable to locate PostgreSQL: set the 'PG_DIR' environment variable, "
            f"or ensure '{installer_path / '3rdparty' / 'versions.env'}' exists and "
            "defines 'PG_DIR'."
        )
        raise click.UsageError(msg)
    return Path(pg_dir_str)


def _app_db_settings(
    *,
    db_host: str | None,
    db_port: int,
    db_user: str,
    db_password: str,
    db_name: str,
    pg_dir: Path,
) -> DbSettings:
    """Build connection settings for the kbot application database.

    Args:
        db_host: External Postgres host, or None to use the internal cluster (localhost).
        db_port: Postgres port.
        db_user: Postgres application user.
        db_password: Postgres application password.
        db_name: Postgres database name.
        pg_dir: PostgreSQL installation directory, used to locate 'psql'.

    Returns:
        The database settings, without any schema to apply.

    """
    return DbSettings(
        host=db_host or "localhost",
        port=db_port,
        database=db_name,
        user=db_user,
        password=db_password,
        psql_path=pg_dir / "bin" / "psql",
        schema_paths=[],
    )


def _resolve_backup_path(backup_file: Path, workarea_path: Path) -> Path:
    """Resolve the database backup file for 'uninstall'.

    Args:
        backup_file: File or existing directory given by the user (``~`` is
            expanded). A directory gets a timestamped 'dump_<...>.sql' file,
            named like the legacy 'dump_db.sh' does.
        workarea_path: Workarea about to be removed.

    Returns:
        The absolute path of the backup file.

    Raises:
        click.UsageError: If the backup file would be inside the workarea,
            which is removed right after.

    """
    path = backup_file.expanduser()
    if path.is_dir():
        path /= f"dump_{datetime.now().astimezone():%Y%m%d_%H%M%S}.sql"
    path = path.resolve()
    if path.is_relative_to(workarea_path.resolve()):
        msg = f"Backup file '{path}' must be outside the workarea '{workarea_path}', which is removed."
        raise click.UsageError(msg)
    return path


def _check_kbot_workarea(workarea_path: Path) -> None:
    """Check workarea_path is a kbot workarea before acting on it.

    Args:
        workarea_path: Workarea directory given by the user.

    Raises:
        click.UsageError: If the directory has neither 'products/kbot' nor
            'var/products.json' ('products/' is no longer laid out from kbot 2026.01 on).

    """
    if not (workarea_path / "products" / "kbot").is_dir() and not (workarea_path / "var" / "products.json").is_file():
        msg = f"'{workarea_path}' is not a kbot workarea directory (no 'products/kbot' nor 'var/products.json')."
        raise click.UsageError(msg)


def _load_and_learn(
    *,
    workarea_path: Path,
    db_host: str | None,
    db_port: int,
    db_user: str,
    db_password: str,
    db_name: str,
    pg_dir: Path,
    with_load: bool,
    with_learn: bool,
    admin_password: str,
    show_admin_password: bool = False,
) -> None:
    """Load data, set the kbot admin password and optionally train ML models after an install.

    The 'admin' account is always created: without `with_load`, only the
    identity and access management data (permissions, roles, users) is loaded.

    Args:
        workarea_path: Workarea directory holding 'bin/kbot.sh'.
        db_host: External Postgres host, or None to use an internal cluster.
        db_port: Postgres port.
        db_user: Postgres application user.
        db_password: Postgres application password.
        db_name: Postgres database name.
        pg_dir: PostgreSQL installation directory, used to locate 'psql'.
        with_load: Whether to load all the initial data, instead of only the users.
        with_learn: Whether to train ML models.
        admin_password: Clear-text password to set on the kbot 'admin' user.
        show_admin_password: Whether to display `admin_password` once set (generated password).

    """
    if with_load:
        run_kbot_command(workarea_path, "load")
    else:
        # Creates the 'users.conf' accounts (including 'admin') without loading the rest of the data.
        run_kbot_load(workarea_path, "--profiles")

    set_admin_password(
        _app_db_settings(
            db_host=db_host,
            db_port=db_port,
            db_user=db_user,
            db_password=db_password,
            db_name=db_name,
            pg_dir=pg_dir,
        ),
        admin_password,
    )
    if show_admin_password:
        click.echo(f"Generated kbot admin password: {admin_password}")

    if with_learn:
        run_kbot_command(workarea_path, "learn")


def _build_schema_paths(installer_path: Path) -> list[Path]:
    """Build the ordered list of product schema files to apply.

    Every product downloaded alongside the top level product (i.e. every
    subdirectory of ``installer_path`` holding a ``description.xml``) may ship
    its own ``db/init/db_schema.sql``. They are returned in dependency order
    (a product's dependencies before the product itself) so that a schema
    referencing tables defined by a dependency can be applied safely.

    Args:
        installer_path: Installer directory holding the downloaded products.

    Returns:
        Ordered list of ``db/init/db_schema.sql`` paths, one per discovered
        product. Products without a schema file are still listed;
        ``build_database`` skips missing files.

    """
    products = InstallerService(installer_dir=installer_path).load_products_from_disk()
    graph = DependencyGraph(products)
    return [installer_path / name / "db" / "init" / "db_schema.sql" for name in graph.get_topological_order()]


@cli.command(name="install", short_help="Install a product or bundle: installer, workarea and DB.")
@click.option(
    "-b",
    "--bundle",
    type=str,
    default=None,
    help="Bundle name. When set, installs products from a bundle descriptor in storage.",
)
@click.option(
    "-p",
    "--product",
    type=str,
    required=True,
    help="Top level product to install. Its dependencies are always installed too.",
)
@click.option(
    "-v",
    "--version",
    type=str,
    default=None,
    help=(
        "Product version to install (e.g., '2025.03-dev'). Required unless "
        "'-b/--bundle' is used, since a bundle already pins each product's version."
    ),
)
@click.option(
    "-i",
    "--installer-dir",
    type=click.Path(),
    default=lambda: str(Path.home() / "dev" / "installer"),
    help="Installer directory (default: $HOME/dev/installer)",
)
@click.option(
    "-w",
    "--workarea-dir",
    type=click.Path(),
    default=lambda: str(Path.home() / "dev" / "work"),
    help="Workarea directory (default: $HOME/dev/work)",
)
@click.option(
    "--provider",
    type=_PROVIDER_CHOICES,
    multiple=True,
    help=("Specify which providers to use for installation. If not specified, all providers will be tried in order."),
)
@click.option(
    "--storage",
    type=_STORAGE_CHOICES,
    default=StorageBackendEnum.AZURE.value,
    show_default=True,
    help="Storage backend to use when the storage provider is selected.",
)
@click.option(
    "--db-host",
    type=str,
    default=None,
    help="Postgres hostname or IP. When set, an externally managed database is used.",
)
@click.option(
    "--db-port",
    type=int,
    default=5432,
    show_default=True,
    help="Postgres port.",
)
@click.option(
    "--db-user",
    type=str,
    default="kbot_db_user",
    show_default=True,
    help="Postgres user.",
)
@click.option(
    "--db-password",
    type=str,
    default=None,
    help="Postgres password (default: 'kbot_db_pwd', unless --no-db-password is used).",
)
@click.option(
    "--db-name",
    type=str,
    default="kbot_db",
    show_default=True,
    help="Postgres database name.",
)
@click.option(
    "--no-db-password",
    is_flag=True,
    default=False,
    help=(
        "Generate a random password for the Postgres database user (--db-user), instead of "
        "--db-password or its default. Not the kbot 'admin' password (see --no-admin-password)."
    ),
)
@click.option(
    "--skip-python-requirements",
    is_flag=True,
    default=False,
    help=(
        "Skip installing each framework/solution/customer product's requirements.txt "
        "into the 3rdparty Python (via the downloaded kbot/bin/pip3.sh)."
    ),
)
@click.option(
    "--with-load",
    is_flag=True,
    default=False,
    help=(
        "Load all the initial data after installing (runs 'kbot.sh load'). "
        "Without it, only the users, roles and permissions are loaded, so that the 'admin' account exists."
    ),
)
@click.option(
    "--with-learn",
    is_flag=True,
    default=False,
    help="Train ML models after installing (runs 'kbot.sh learn').",
)
@click.option(
    "--no-admin-password",
    is_flag=True,
    default=False,
    help=("Generate a random kbot admin password instead of reading 'KBOT_ADMIN_PASSWORD'."),
)
@click.option(
    "-V",
    "--verbose",
    is_flag=True,
    default=False,
    help="Show detailed output (skipped products, provider download details).",
)
@click.option(
    "--force-recreate",
    is_flag=True,
    default=False,
    help="Delete an existing '--workarea-dir' before installing, instead of cancelling.",
)
@click.option(
    "--from-dump",
    type=click.Path(exists=True, dir_okay=False),
    default=None,
    help=(
        "Restore this database dump ('dump_db.sh', 'uninstall --backup-file') instead of creating an empty "
        "database, then upgrade it ('upgrade_db.sh', 'upgrade_patch.sh'). The dump holds the users: "
        "the admin password is neither read nor set."
    ),
)
def install(
    installer_dir: str,
    workarea_dir: str,
    product: str,
    version: str | None,
    bundle: str | None,
    *,
    provider: tuple[str, ...] = (),
    storage: str = StorageBackendEnum.AZURE.value,
    db_host: str | None = None,
    db_port: int = 5432,
    db_user: str = "kbot_db_user",
    db_password: str | None = None,
    db_name: str = "kbot_db",
    no_db_password: bool = False,
    skip_python_requirements: bool = False,
    with_load: bool = False,
    with_learn: bool = False,
    no_admin_password: bool = False,
    verbose: bool = False,
    force_recreate: bool = False,
    from_dump: str | None = None,
) -> None:
    """Install a kbot product or bundle: build the installer, workarea, and database.

    Without '-b', installs the given product at '-v/--version' together with
    all of its dependencies. With '-b', installs every product pinned by the
    bundle descriptor; '-p' then defines the top level product.

    The installer directory is built first (download), then the workarea is
    laid out from it and its 'var/license.key' is validated (the installation
    stops on a missing or invalid license), then the database is prepared and
    initialized: every downloaded product's 'db/init/db_schema.sql' is applied,
    in dependency order (dependencies before the products that depend on them).
    The users, roles and permissions are then loaded (all the data with
    '--with-load') and the 'admin' password is set from 'KBOT_ADMIN_PASSWORD'
    (or generated with '--no-admin-password').

    With '--from-dump', the database is restored from the dump instead (a
    'var/db' left by 'uninstall' is first moved to 'var/db_pg<major>_<timestamp>'),
    then upgraded ('upgrade_db.sh', 'upgrade_patch.sh'); the installed products
    versions are recorded, all the data is loaded with '--with-load'.

    If '--workarea-dir' already exists, the installation is cancelled before
    anything is downloaded or built, unless it only holds the 'var/' directory
    left by 'uninstall' (reused; its internal database 'var/db' requires
    '--from-dump') or '--force-recreate' is given, in which case the existing
    directory is deleted first.

    \b
    Examples:
        KBOT_ADMIN_PASSWORD='secret' kbot-installer install -b ev-basic-00018 -p site-konverso \\
            --with-load --with-learn --workarea-dir ~/dev/work --installer-dir ~/dev/installer
        KBOT_ADMIN_PASSWORD='secret' kbot-installer install -p site-konverso -v 2025.03-dev --with-load \\
            --workarea-dir ~/dev/work --installer-dir ~/dev/installer
        kbot-installer install -p site-konverso -v 2025.03-dev --force-recreate --no-admin-password \\
            --workarea-dir ~/dev/work --installer-dir ~/dev/installer
        kbot-installer install -p site-konverso -v 2026.01 --from-dump ~/backups/kbot.sql

    """
    if not bundle and not version:
        msg = "Option '-v/--version' is required when installing a product without '-b/--bundle'."
        raise click.UsageError(msg)

    dump_path = None if from_dump is None else Path(from_dump).expanduser().resolve()
    # Resolved before anything is downloaded: the 'admin' account is created by every install
    # (a dump already holds it).
    admin_password, generated_admin_password = (
        (None, None) if dump_path is not None else resolve_admin_password(no_password=no_admin_password)
    )

    installer_path = Path(installer_dir)
    workarea_path = Path(workarea_dir)
    _prepare_workarea_dir(workarea_path, force_recreate=force_recreate, from_dump=dump_path)

    try:
        _run_install(
            installer_path=installer_path,
            workarea_path=workarea_path,
            product=product,
            version=version,
            bundle=bundle,
            provider=provider,
            storage=storage,
            db_host=db_host,
            db_port=db_port,
            db_user=db_user,
            db_password=db_password,
            db_name=db_name,
            no_db_password=no_db_password,
            skip_python_requirements=skip_python_requirements,
            with_load=with_load,
            with_learn=with_learn,
            admin_password=admin_password,
            show_admin_password=generated_admin_password is not None,
            verbose=verbose,
            from_dump=dump_path,
        )
        click.echo("Installation completed successfully.")

    except click.UsageError:
        raise
    except click.Abort:
        raise
    except Exception as e:
        click.echo(f"Error installing product: {e}", err=True)
        raise click.Abort from e


def _prepare_workarea_dir(workarea_path: Path, *, force_recreate: bool, from_dump: Path | None) -> None:
    """Check the workarea directory can be installed into, deleting it with '--force-recreate'.

    Args:
        workarea_path: Workarea directory to install.
        force_recreate: '--force-recreate' flag: delete an existing directory.
        from_dump: '--from-dump' file, required to reuse a 'var/db' left by 'uninstall'.

    Raises:
        click.Abort: If the directory holds anything else than a 'var/' directory
            left by 'uninstall', or a 'var/db' without '--from-dump'.

    """
    if not workarea_path.exists():
        return
    if force_recreate:
        click.echo(f"Deleting existing workarea directory '{workarea_path}' (--force-recreate)...")
        shutil.rmtree(workarea_path)
        return
    if {child.name for child in workarea_path.iterdir()} == {"var"}:
        if (workarea_path / "var" / "db").exists() and from_dump is None:
            click.echo(
                f"Workarea directory '{workarea_path}' holds a database in 'var/db': restore a dump into it "
                "with --from-dump, or delete the directory with --force-recreate. Installation cancelled.",
                err=True,
            )
            raise click.Abort
        click.echo(f"Reusing the 'var/' directory left in '{workarea_path}' by 'uninstall'.")
        return
    click.echo(f"Workarea directory '{workarea_path}' already exists. Installation cancelled.", err=True)
    raise click.Abort


def _run_install(
    *,
    installer_path: Path,
    workarea_path: Path,
    product: str,
    version: str | None,
    bundle: str | None,
    provider: tuple[str, ...],
    storage: str,
    db_host: str | None,
    db_port: int,
    db_user: str,
    db_password: str | None,
    db_name: str,
    no_db_password: bool,
    skip_python_requirements: bool,
    with_load: bool,
    with_learn: bool,
    admin_password: str | None,
    show_admin_password: bool,
    verbose: bool,
    from_dump: Path | None,
    convert_settings: Collection[str] = (),
) -> None:
    """Download the products, lay out the workarea, then create or restore the database.

    Args:
        installer_path: Installer directory to download the products into.
        workarea_path: Workarea directory to lay out (missing, or holding only 'var/').
        product: Top level product.
        version: Product version, or None with a bundle.
        bundle: Bundle descriptor, or None.
        provider: Providers to download with (all when empty).
        storage: Storage backend name.
        db_host: External Postgres host, or None for the internal database.
        db_port: Postgres port.
        db_user: Postgres application user.
        db_password: Postgres application password, or None for the default one.
        db_name: Postgres database name.
        no_db_password: Whether to generate a random database password.
        skip_python_requirements: Whether to skip installing the products' python requirements.
        with_load: Whether to load all the data.
        with_learn: Whether to train ML models.
        admin_password: Password to set on the kbot 'admin' user, or None with `from_dump`.
        show_admin_password: Whether to display `admin_password` once set (generated password).
        verbose: Whether to show detailed download output.
        from_dump: Dump to restore and upgrade instead of creating an empty database.
        convert_settings: Products whose 'conf/kbot.conf' is converted to 'conf/kbot.json'
            once the workarea is laid out (products coming from a kbot older than 2026.01).

    """
    downloadable = build_downloadable(
        product=product,
        version=version,
        bundle=bundle,
        installer_path=installer_path,
        provider=provider,
        storage_backend=StorageBackendEnum(storage),
        include_dependencies=True,
        verbose=verbose,
    )
    downloadable.download(installer_path)

    var_path = workarea_path / "var"
    if var_path.is_dir():
        # Links of the previous installation: the workarea rules lay them out again.
        remove_installer_links(var_path, installer_path.resolve())
    build_workarea(installer_path=installer_path, workarea_path=workarea_path).install()
    validate_license(workarea_path)

    if not skip_python_requirements:
        install_product_python_requirements(installer_path)

    if convert_settings:
        click.echo(f"Converting the settings of {', '.join(convert_settings)} to 'conf/kbot.json'...")
        convert_product_settings(workarea_path, installer_path.resolve(), convert_settings)

    password, generated_password = resolve_db_password(db_password, no_password=no_db_password)

    # A 'psql' client (from the same 3rdparty PG_DIR) is required in every
    # mode to apply schema/upgrade files, even against an external database.
    pg_dir = _resolve_pg_dir(installer_path)
    prepend_thirdparty_ld_library_path(installer_path)

    if from_dump is not None:
        db = create_database(
            db_host=db_host,
            db_port=db_port,
            db_user=db_user,
            password=password,
            db_name=db_name,
            workarea_path=workarea_path,
            pg_dir=pg_dir,
            admin_password=os.environ.get("PG_ADMIN_PASSWORD", "postgres"),
        )
        _restore_database(db, from_dump, workarea_path)
        if generated_password is not None:
            click.echo(f"Generated database password for '{db_user}': {generated_password}")
        _upgrade_database_content(installer_path, workarea_path, with_load=with_load, with_learn=with_learn)
        return

    build_database(
        schema_paths=_build_schema_paths(installer_path),
        db_host=db_host,
        db_port=db_port,
        db_user=db_user,
        password=password,
        db_name=db_name,
        workarea_path=workarea_path,
        pg_dir=pg_dir,
        admin_password=os.environ.get("PG_ADMIN_PASSWORD", "postgres"),
    )
    if generated_password is not None:
        click.echo(f"Generated database password for '{db_user}': {generated_password}")

    if admin_password is None:
        msg = "An admin password is required to install an empty database."
        raise ValueError(msg)
    _load_and_learn(
        workarea_path=workarea_path,
        db_host=db_host,
        db_port=db_port,
        db_user=db_user,
        db_password=password,
        db_name=db_name,
        pg_dir=pg_dir,
        with_load=with_load,
        with_learn=with_learn,
        admin_password=admin_password,
        show_admin_password=show_admin_password,
    )


def _previous_data_dir(pg_data: Path, data_version: str | None) -> Path:
    """Name the directory an internal database data directory is moved to before being rebuilt.

    Args:
        pg_data: Data directory ('<workarea>/var/db').
        data_version: PostgreSQL major version that initialized it, if known.

    Returns:
        'var/db_pg<major>_<timestamp>', or 'var/db_<timestamp>' when the version is unknown.

    """
    timestamp = f"{datetime.now().astimezone():%Y%m%d_%H%M%S}"
    if data_version is None:
        return pg_data.with_name(f"db_{timestamp}")
    return pg_data.with_name(f"db_pg{data_version}_{timestamp}")


def _restore_database(db: DatabaseBackend, dump: Path, workarea_path: Path) -> None:
    """Restore a dump into the database, setting an existing internal data directory aside.

    An internal data directory may have been created by another PostgreSQL
    major version, which the current binaries cannot start: it is kept as
    'var/db_pg<major>_<timestamp>' and a new cluster is created.

    Args:
        db: Database backend.
        dump: Plain SQL dump to restore.
        workarea_path: Workarea directory holding the internal database.

    """
    pg_data = workarea_path / "var" / "db"
    if isinstance(db, InternalDatabase) and pg_data.exists():
        db.stop()
        previous = _previous_data_dir(pg_data, db.data_major_version())
        click.echo(f"Restoring the database from '{dump}' (previous data directory moved to '{previous}')...")
        db.rebuild_from_backup(dump, previous)
        return
    click.echo(f"Restoring the database from '{dump}'...")
    db.restore(dump)


def _upgrade_database_content(installer_path: Path, workarea_path: Path, *, with_load: bool, with_learn: bool) -> None:
    """Upgrade a restored or kept database to the installed products, then load and learn.

    Args:
        installer_path: Installer directory, found by the kbot scripts through 'KBOT_INSTALLER'.
        workarea_path: Workarea directory holding the 'bin/' scripts.
        with_load: Whether to run 'kbot.sh load'; otherwise only the products versions are recorded.
        with_learn: Whether to run 'kbot.sh learn'.

    """
    # The kbot scripts ('upgrade_db.sh', 'upgrade_patch.sh', ...) find the products through it.
    os.environ["KBOT_INSTALLER"] = str(installer_path.resolve())
    run_workarea_script(workarea_path, "pg.sh", "start")
    run_workarea_script(workarea_path, "redis.sh", "start")
    run_workarea_script(workarea_path, "upgrade_db.sh")
    run_workarea_script(workarea_path, "upgrade_patch.sh")
    if with_load:
        # Also refreshes the 'products' table versions, so the patches are not applied again.
        run_kbot_command(workarea_path, "load")
    else:
        persist_products(workarea_path)
    if with_learn:
        run_kbot_command(workarea_path, "learn")


@cli.command(name="update")
@click.option(
    "--installer",
    is_flag=True,
    default=False,
    help=(
        "Update the installer directory: move a bundle install to the latest bundle "
        "of the same name and major.minor, otherwise download the latest storage "
        "artifact of each product's branch (skipped when it holds the installed commit); "
        "git working copies are checked out on their version branch and pulled "
        "(they must have no uncommitted changes)."
    ),
)
@click.option(
    "--workarea",
    is_flag=True,
    default=False,
    help="Update the workarea.",
)
@click.option(
    "--how",
    type=_HOW_CHOICES,
    default=UpdatableName.INTERACTIVE.value,
    show_default=True,
    help="Update strategy to apply.",
)
@click.option(
    "-i",
    "--installer-dir",
    type=click.Path(),
    default=lambda: str(Path.home() / "dev" / "installer"),
    help="Installer directory (default: $HOME/dev/installer)",
)
@click.option(
    "-w",
    "--workarea-dir",
    type=click.Path(),
    default=lambda: str(Path.home() / "dev" / "work"),
    help="Workarea directory (default: $HOME/dev/work)",
)
@click.option(
    "--storage",
    type=_STORAGE_CHOICES,
    default=StorageBackendEnum.AZURE.value,
    show_default=True,
    help="Storage backend holding bundles/artifacts for '--installer'.",
)
@click.option(
    "--skip-python-requirements",
    is_flag=True,
    default=False,
    help=(
        "Skip installing each framework/solution/customer product's requirements.txt "
        "into the 3rdparty Python (via the downloaded kbot/bin/pip3.sh)."
    ),
)
@click.option(
    "-V",
    "--verbose",
    is_flag=True,
    default=False,
    help="Show detailed output (skipped products, provider download details).",
)
def update(
    installer_dir: str,
    workarea_dir: str,
    *,
    installer: bool = False,
    workarea: bool = False,
    how: str = UpdatableName.INTERACTIVE.value,
    storage: str = StorageBackendEnum.AZURE.value,
    skip_python_requirements: bool = False,
    verbose: bool = False,
) -> None:
    """Update parts of an existing kbot installation.

    '--installer' updates the products of the installer directory: a bundle
    install moves to the latest bundle of the same name and 'major.minor',
    any other install downloads the latest storage artifact of each product's
    build branch, unless the description published next to the artifact shows
    the installed commit, and git working copies are checked out on their
    version branch then pulled (a working copy with uncommitted changes is
    reported as an error and left untouched). Products left unchanged are
    reported as up to date. '--workarea' updates the workarea in place,
    using the strategy given by '--how'. Each framework/solution/customer
    product's 'requirements.txt' is then installed (unless '--skip-python-requirements').
    The command fails when any product could not be updated.

    \b
    Examples:
        kbot-installer update --installer
        kbot-installer update --installer --workarea --storage s3 -i ~/dev/installer -w ~/dev/work
        kbot-installer update --workarea --how repair

    """
    if not installer and not workarea:
        msg = "Nothing to update: specify what to update ('--installer' and/or '--workarea')."
        raise click.UsageError(msg)

    installer_path = Path(installer_dir)
    failed: list[str] = []
    try:
        if installer:
            failed = InstallerUpdatable(
                installer_path=installer_path,
                storage_backend=StorageBackendEnum(storage),
                verbose=verbose,
            )()

        if workarea:
            installable = build_workarea(
                installer_path=installer_path,
                workarea_path=Path(workarea_dir),
            )
            mode = UpdatableName(how)
            # Only the interactive strategy may prompt (e.g. before removing the unused 'tests' directory).
            installable.update_mode = mode == UpdatableName.INTERACTIVE
            WorkareaUpdatable(installable=installable, mode=mode)()

        if not skip_python_requirements:
            install_product_python_requirements(installer_path)

    except click.UsageError:
        raise
    except Exception as e:
        # Failed product updates often explain a later error (e.g. a missing 3rdparty).
        if failed:
            click.echo(f"Update finished with errors for: {', '.join(failed)}", err=True)
        click.echo(f"Error updating: {e}", err=True)
        raise click.Abort from e

    if failed:
        click.echo(f"Update finished with errors for: {', '.join(failed)}", err=True)
        raise click.Abort
    click.echo("Update completed successfully.")


@cli.command(name="upgrade", short_help="Upgrade an installation to a newer release.")
@click.option(
    "-p",
    "--product",
    type=str,
    default=None,
    help="Installed product to upgrade, with all its dependencies (installs not made from a bundle).",
)
@click.option(
    "-v",
    "--version",
    type=str,
    default=None,
    help=(
        "Version to upgrade to (e.g., '2026.01'). With a bundle install, the latest bundle "
        "of the installed bundle's name for that version is used."
    ),
)
@click.option(
    "-b",
    "--bundle",
    type=str,
    default=None,
    help="Exact bundle descriptor to upgrade to (e.g. 'ev-basic-2026.01.0003').",
)
@click.option(
    "-B",
    "--branch",
    type=str,
    default=None,
    help=(
        "Branch to move the git working copies to first (e.g. a feature branch); those lacking it "
        "move to 'release-<version>-dev', then to their default branch. Requires '-v/--version'."
    ),
)
@click.option(
    "-i",
    "--installer-dir",
    type=click.Path(),
    default=lambda: str(Path.home() / "dev" / "installer"),
    help="Installer directory (default: $HOME/dev/installer)",
)
@click.option(
    "-w",
    "--workarea-dir",
    type=click.Path(),
    default=lambda: str(Path.home() / "dev" / "work"),
    help="Workarea directory (default: $HOME/dev/work)",
)
@click.option(
    "--provider",
    type=_PROVIDER_CHOICES,
    multiple=True,
    help=("Specify which providers to download products with. If not specified, all providers will be tried in order."),
)
@click.option(
    "--storage",
    type=_STORAGE_CHOICES,
    default=StorageBackendEnum.AZURE.value,
    show_default=True,
    help="Storage backend holding bundles/artifacts.",
)
@click.option(
    "--backup-file",
    type=click.Path(),
    default=None,
    help="File to back up the database into before upgrading (default: '<installer-dir>/backup_<timestamp>.sql').",
)
@click.option(
    "--no-backup",
    is_flag=True,
    default=False,
    help=(
        "Do not back up the database before upgrading. The upgrade then fails if the new 3rdparty "
        "ships another PostgreSQL major version: the internal database is rebuilt from the backup."
    ),
)
@click.option(
    "--db-port",
    type=int,
    default=5432,
    show_default=True,
    help="Postgres port (used to rebuild the internal database on a PostgreSQL major version change).",
)
@click.option(
    "--db-user",
    type=str,
    default="kbot_db_user",
    show_default=True,
    help="Postgres user (used to rebuild the internal database on a PostgreSQL major version change).",
)
@click.option(
    "--db-password",
    type=str,
    default=None,
    help=(
        "Postgres password (used to rebuild the internal database on a PostgreSQL major version change; "
        "default: 'kbot_db_pwd')."
    ),
)
@click.option(
    "--db-name",
    type=str,
    default="kbot_db",
    show_default=True,
    help="Postgres database name (used to rebuild the internal database on a PostgreSQL major version change).",
)
@click.option(
    "--with-learn",
    is_flag=True,
    default=False,
    help="Train ML models after upgrading (runs 'kbot.sh learn').",
)
@click.option(
    "--no-load",
    is_flag=True,
    default=False,
    help="Do not run 'kbot.sh load' after the database upgrade; only the installed products versions are recorded.",
)
@click.option(
    "--from-dump",
    type=click.Path(exists=True, dir_okay=False),
    default=None,
    help=(
        "Restore the database from this dump instead of backing up and upgrading the current one; "
        "the current data directory is kept as 'var/db_pg<major>_<timestamp>'."
    ),
)
@click.option(
    "--ignore-indexations",
    is_flag=True,
    default=False,
    help=(
        "Upgrade even while data sources are being indexed: stopping kbot interrupts their indexation, "
        "and they show as failed after the upgrade until they are indexed again."
    ),
)
@click.option(
    "--skip-python-requirements",
    is_flag=True,
    default=False,
    help=(
        "Skip installing each framework/solution/customer product's requirements.txt "
        "into the 3rdparty Python (via the downloaded kbot/bin/pip3.sh)."
    ),
)
@click.option(
    "--force",
    is_flag=True,
    default=False,
    help=(
        "Keep symlinked and locally built products (e.g. a 'make' of ~/dev/git/kbot) as they are "
        "instead of cancelling the upgrade: they are neither replaced nor removed."
    ),
)
@click.option(
    "-y",
    "--yes",
    is_flag=True,
    default=False,
    help="Do not ask for confirmation; back up the database to the default file unless --backup-file/--no-backup.",
)
@click.option(
    "-V",
    "--verbose",
    is_flag=True,
    default=False,
    help="Show detailed output (skipped products, provider download details).",
)
def upgrade(
    installer_dir: str,
    workarea_dir: str,
    product: str | None,
    version: str | None,
    bundle: str | None,
    *,
    branch: str | None = None,
    provider: tuple[str, ...] = (),
    storage: str = StorageBackendEnum.AZURE.value,
    backup_file: str | None = None,
    no_backup: bool = False,
    db_port: int = 5432,
    db_user: str = "kbot_db_user",
    db_password: str | None = None,
    db_name: str = "kbot_db",
    with_learn: bool = False,
    no_load: bool = False,
    from_dump: str | None = None,
    ignore_indexations: bool = False,
    skip_python_requirements: bool = False,
    force: bool = False,
    yes: bool = False,
    verbose: bool = False,
) -> None:
    """Upgrade a kbot installation to a newer release (e.g. 2025.03 to 2026.01).

    The target is either an installed product and its whole new dependency
    closure ('-p'/'-v'), the latest bundle of the installed bundle's name
    for '-v', or the exact bundle '-b'. Steps:

    \b
    1. Check the installer, without modifying it: symlinked or locally built
       products (kept as they are with --force), and git working copies with
       uncommitted changes or with none of the branches below, cancel the upgrade.
       So do data sources being indexed (stopping kbot would interrupt them),
       unless --ignore-indexations or --from-dump.
    2. Stop kbot ('kbot.sh stop'), so that nothing writes to the database while
       it is backed up.
    3. Back up the database ('bin/dump_db.sh').
    4. Check out each git working copy on the first branch it has among
       '-B/--branch', 'release-<version>-dev' and its default branch (origin's
       HEAD, else 'master'), download the storage products again, and remove
       the products no longer needed
       (git working copies are moved to '<installer-dir>/.removed_<timestamp>/').
    5. Relink the workarea (repair strategy) and install the python requirements.
    6. If the new 3rdparty ships another PostgreSQL major version than the one
       the internal database ('<workarea-dir>/var/db') was created with, move
       'var/db' to 'var/db_pg<old major>_<timestamp>/', create a new cluster
       and load the backup into it (not possible with --no-backup).
    7. Upgrade the database ('upgrade_db.sh', then 'upgrade_patch.sh'), then
       'kbot.sh load' (with --no-load, only the products versions are recorded)
       and 'kbot.sh learn' with --with-learn. With --from-dump, the database is
       restored from that dump at step 6 instead, and step 2 is skipped.
    8. Restart kbot ('kbot.sh restart').

    From a kbot installation older than 2026.01 (PostgreSQL and workarea layout
    change), the installation is rebuilt instead, with '-p' and '-v':

    \b
    1. Stop kbot, then back up the database ('bin/dump_db.sh') into
       '--backup-file' (default: '<installer-dir>/../backup_<timestamp>.sql'),
       unless --from-dump. Data sources being indexed cancel the upgrade first,
       as above.
    2. Move '<installer-dir>' to '<installer-dir>.<old version>'.
    3. Remove the workarea files, except 'var/' (indexed files, caches, models).
    4. Copy the site products of the previous installer, then install '-p' at
       '-v' (download, workarea, python requirements), converting the copied
       sites' 'conf/kbot.conf' to the 'conf/kbot.json' kbot reads from 2026.01 on.
    5. Restore the dump into a new database ('var/db' is kept as
       'var/db_pg<old major>_<timestamp>'), upgrade it as in step 7 above,
       then restart kbot.

    \b
    Examples:
        kbot-installer upgrade -p site-konverso -v 2026.01
        kbot-installer upgrade -p site-konverso -v 2026.01 -B KB-12345
        kbot-installer upgrade -p site-konverso -v 2026.01 -B KB-12345 --force
        kbot-installer upgrade -v 2026.01 -y
        kbot-installer upgrade -b ev-basic-2026.01.0003 --backup-file ~/backups/kbot.sql
        kbot-installer upgrade -p site-konverso -v 2026.01 --no-load -y

    """
    installer_path = Path(installer_dir)
    workarea_path = Path(workarea_dir)
    dump_path = None if from_dump is None else Path(from_dump).expanduser().resolve()
    db_password = resolve_db_password(db_password, no_password=False)[0]

    installed_kbot = _installed_kbot_version(installer_path)
    if installed_kbot and installed_kbot < KBOT_2026_01:
        _check_kbot_workarea(workarea_path)
        _upgrade_legacy(
            installed_kbot,
            installer_path,
            workarea_path,
            product=product,
            version=version,
            bundle=bundle,
            branch=branch,
            provider=provider,
            storage=storage,
            backup_file=backup_file,
            no_backup=no_backup,
            from_dump=dump_path,
            ignore_indexations=ignore_indexations,
            db_port=db_port,
            db_user=db_user,
            db_password=db_password,
            db_name=db_name,
            with_load=not no_load,
            with_learn=with_learn,
            skip_python_requirements=skip_python_requirements,
            yes=yes,
            verbose=verbose,
        )
        return

    _check_upgrade_options(
        installer_path,
        product,
        version,
        bundle,
        backup_file,
        branch=branch,
        no_backup=no_backup,
        from_dump=dump_path,
    )
    _check_kbot_workarea(workarea_path)

    # The kbot scripts ('upgrade_db.sh', 'upgrade_patch.sh', ...) find the products through it.
    os.environ["KBOT_INSTALLER"] = str(installer_path.resolve())

    upgradable = InstallerUpgradable(
        installer_path=installer_path,
        storage_backend=StorageBackendEnum(storage),
        product=product,
        version=version,
        bundle=bundle,
        branch=branch,
        provider=provider,
        force=force,
        verbose=verbose,
    )
    try:
        upgradable.check()
    except UpgradeError as e:
        click.echo(str(e), err=True)
        raise click.Abort from e
    click.echo(f"Upgrading '{installer_path}' and '{workarea_path}' to {upgradable.target}.")
    for note in upgradable.notes:
        click.echo(f"  - {note}")
    if not yes:
        click.confirm("Continue with upgrade?", abort=True)

    backup_path = (
        None
        if dump_path is not None
        else _resolve_upgrade_backup_path(installer_path, backup_file, no_backup=no_backup, yes=yes)
    )
    # After the prompts: an indexation may start while the operator answers them.
    if dump_path is None and not ignore_indexations:
        _check_workarea_indexations(
            installer_path, workarea_path, db_port=db_port, db_user=db_user, db_password=db_password, db_name=db_name
        )

    try:
        _run_upgrade(
            upgradable,
            installer_path,
            workarea_path,
            backup_path,
            db_port=db_port,
            db_user=db_user,
            db_password=db_password,
            db_name=db_name,
            skip_python_requirements=skip_python_requirements,
            with_load=not no_load,
            with_learn=with_learn,
            from_dump=dump_path,
        )
    except click.UsageError:
        raise
    except click.Abort:
        raise
    except Exception as e:
        click.echo(f"Error upgrading: {e}", err=True)
        if backup_path is not None or dump_path is not None:
            click.echo(
                f"The database backup is '{backup_path or dump_path}' (restore it with 'bin/restore_db.sh').",
                err=True,
            )
        raise click.Abort from e
    click.echo("Upgrade completed successfully.")


def _installed_kbot_version(installer_path: Path) -> Version:
    """Read the version of the kbot product installed in the installer directory.

    Args:
        installer_path: Installer directory.

    Returns:
        The 'kbot/description.xml' version, empty if there is none.

    """
    description_xml = installer_path / "kbot" / "description.xml"
    if not description_xml.is_file():
        return Version.empty()
    return Product.from_xml_file(description_xml).version


def _upgrade_legacy(
    old: Version,
    installer_path: Path,
    workarea_path: Path,
    *,
    product: str | None,
    version: str | None,
    bundle: str | None,
    branch: str | None,
    provider: tuple[str, ...],
    storage: str,
    backup_file: str | None,
    no_backup: bool,
    from_dump: Path | None,
    ignore_indexations: bool,
    db_port: int,
    db_user: str,
    db_password: str,
    db_name: str,
    with_load: bool,
    with_learn: bool,
    skip_python_requirements: bool,
    yes: bool,
    verbose: bool,
) -> None:
    """Upgrade an installation older than kbot 2026.01 by installing the target version again.

    PostgreSQL changes major version and the workarea layout changes in 2026.01:
    the database is dumped, the installer is moved aside and installed again,
    the workarea is laid out again around its 'var/', and the dump is restored
    into a new database, then upgraded.

    Args:
        old: Installed kbot version.
        installer_path: Installer directory, moved to '<installer>.<old version>'.
        workarea_path: Workarea directory, cleared except 'var/'.
        product: '-p/--product' value.
        version: '-v/--version' value.
        bundle: '-b/--bundle' value (refused).
        branch: '-B/--branch' value (refused).
        provider: Providers to download with.
        storage: Storage backend name.
        backup_file: '--backup-file' value.
        no_backup: '--no-backup' flag (requires `from_dump`).
        from_dump: Dump to restore instead of dumping the current database.
        ignore_indexations: Whether to go on while data sources are being indexed.
        db_port: Postgres port.
        db_user: Postgres user.
        db_password: Postgres password.
        db_name: Postgres database name.
        with_load: Whether to run 'kbot.sh load' after the database upgrade.
        with_learn: Whether to run 'kbot.sh learn'.
        skip_python_requirements: Whether to skip installing the products' python requirements.
        yes: Whether to skip the confirmation and the backup file prompt.
        verbose: Whether to show detailed download output.

    Raises:
        click.UsageError: If the options cannot upgrade this installation.
        click.ClickException: If data sources are being indexed.
        click.Abort: If a step fails after the checks.

    """
    old_label = f"{old.major}.{old.minor:02d}"
    _check_legacy_upgrade_options(
        old_label,
        installer_path,
        product=product,
        version=version,
        bundle=bundle,
        branch=branch,
        backup_file=backup_file,
        no_backup=no_backup,
        from_dump=from_dump,
    )
    if product is None or version is None:  # Checked above, for the type checker.
        return

    # The kbot scripts of the previous installation ('dump_db.sh', 'kbot.sh') find the products through it.
    os.environ["KBOT_INSTALLER"] = str(installer_path.resolve())
    prepend_thirdparty_ld_library_path(installer_path)
    old_db = create_database(
        db_host=None,
        db_port=db_port,
        db_user=db_user,
        password=db_password,
        db_name=db_name,
        workarea_path=workarea_path,
        pg_dir=_resolve_pg_dir(installer_path),
    )
    timestamp = f"{datetime.now().astimezone():%Y%m%d_%H%M%S}"
    dump = _resolve_legacy_dump(installer_path, workarea_path, backup_file, from_dump, yes=yes, timestamp=timestamp)

    previous = installer_path.with_name(f"{installer_path.name}.{old_label}")
    if previous.exists():
        previous = previous.with_name(f"{previous.name}_{timestamp}")
    click.echo(
        f"Upgrading kbot {old_label} to {version}: '{installer_path}' is moved to '{previous}' and installed "
        f"again, '{workarea_path}' is laid out again (its 'var/' directory is kept), and the database is "
        f"restored from '{dump}' then upgraded."
    )
    if not yes:
        click.confirm("Continue with upgrade?", abort=True)
    # After the prompts: an indexation may start while the operator answers them.
    if from_dump is None and not ignore_indexations:
        _check_no_running_indexation(old_db)

    moved = False
    try:
        # Stopped first: indexations or conversations writing during the dump would leave it inconsistent.
        _stop_kbot(workarea_path)
        if from_dump is None:
            run_workarea_script(workarea_path, "pg.sh", "start")
            click.echo(f"Backing up database to '{dump}'...")
            run_workarea_script(workarea_path, "dump_db.sh", "-f", str(dump))
        if isinstance(old_db, InternalDatabase):
            old_db.stop()

        click.echo(f"Moving '{installer_path}' to '{previous}'...")
        installer_path.rename(previous)
        moved = True

        click.echo(f"Removing workarea files from '{workarea_path}', except 'var/'...")
        clear_workarea(workarea_path, keep={"var"})

        sites = _copy_site_products(previous, installer_path)
        _run_install(
            installer_path=installer_path,
            workarea_path=workarea_path,
            product=product,
            version=version,
            bundle=None,
            provider=provider,
            storage=storage,
            db_host=None,
            db_port=db_port,
            db_user=db_user,
            db_password=db_password,
            db_name=db_name,
            no_db_password=False,
            skip_python_requirements=skip_python_requirements,
            with_load=with_load,
            with_learn=with_learn,
            admin_password=None,
            show_admin_password=False,
            verbose=verbose,
            from_dump=dump,
            convert_settings=[
                name
                for name in sites
                if (installer_path / name / "conf" / "kbot.conf").is_file()
                and not (installer_path / name / "conf" / "kbot.json").exists()
            ],
        )
        run_kbot_command(workarea_path, "restart")
    except click.Abort:
        raise
    except Exception as e:
        click.echo(f"Error upgrading: {e}", err=True)
        if moved:
            click.echo(f"The previous installer is '{previous}' and the database backup '{dump}'.", err=True)
        else:
            click.echo(f"The database backup is '{dump}'.", err=True)
        raise click.Abort from e
    click.echo("Upgrade completed successfully.")


def _resolve_legacy_dump(
    installer_path: Path,
    workarea_path: Path,
    backup_file: str | None,
    from_dump: Path | None,
    *,
    yes: bool,
    timestamp: str,
) -> Path:
    """Choose the dump the database is restored from when upgrading an installation older than kbot 2026.01.

    Args:
        installer_path: Installer directory, moved during the upgrade.
        workarea_path: Workarea directory, cleared during the upgrade.
        backup_file: '--backup-file' value.
        from_dump: '--from-dump' file.
        yes: '-y/--yes' flag: use the default file without asking.
        timestamp: Timestamp of the default file name.

    Returns:
        `from_dump`, else the absolute file to back up the database into.

    Raises:
        click.UsageError: If the file is inside the installer or the workarea.

    """
    if from_dump is not None:
        dump = from_dump
    else:
        default_dump = installer_path.parent / f"backup_{timestamp}.sql"
        chosen = backup_file or (str(default_dump) if yes else click.prompt("Backup file", default=str(default_dump)))
        dump = Path(chosen).expanduser().resolve()
    if any(dump.is_relative_to(path.resolve()) for path in (installer_path, workarea_path)):
        msg = f"Backup file '{dump}' must be outside '{installer_path}' and '{workarea_path}', which are moved and cleared."
        raise click.UsageError(msg)
    return dump


def _stop_kbot(workarea_path: Path) -> None:
    """Stop the kbot services, warning when 'kbot.sh stop' fails.

    The upgrade goes on: 'upgrade_db.sh' itself refuses to run while core or Apache are still up,
    and 'uninstall' stops the internal database explicitly.

    Args:
        workarea_path: Workarea directory holding 'bin/kbot.sh'.

    """
    click.echo("Stopping kbot services...")
    try:
        run_kbot_command(workarea_path, "stop")
    except (RuntimeError, OSError) as e:
        click.echo(f"Warning: {e}", err=True)


def _check_workarea_indexations(
    installer_path: Path,
    workarea_path: Path,
    *,
    db_port: int,
    db_user: str,
    db_password: str,
    db_name: str,
) -> None:
    """Refuse to stop kbot while it indexes data sources of the workarea's internal database.

    Like '_rebuild_database_on_pg_major_change', nothing is checked without a 3rdparty PostgreSQL.

    Args:
        installer_path: Installer directory, holding the 3rdparty PostgreSQL.
        workarea_path: Workarea directory, holding the internal database.
        db_port: Postgres port.
        db_user: Postgres user.
        db_password: Postgres password.
        db_name: Postgres database name.

    Raises:
        click.ClickException: If data sources are being indexed, or if the database cannot be queried.

    """
    pg_dir = os.environ.get("PG_DIR") or resolve_pg_dir_str(installer_path)
    if not pg_dir:
        return
    prepend_thirdparty_ld_library_path(installer_path)
    db = create_database(
        db_host=None,
        db_port=db_port,
        db_user=db_user,
        password=db_password,
        db_name=db_name,
        workarea_path=workarea_path,
        pg_dir=Path(pg_dir),
    )
    _check_no_running_indexation(db)


def _check_no_running_indexation(db: DatabaseBackend) -> None:
    """Refuse to stop kbot while it indexes data sources.

    Stopping kbot interrupts the indexation: the database keeps the data source as being
    indexed, with part of its articles, and it shows as failed after the upgrade.

    Args:
        db: Database backend of the workarea.

    Raises:
        click.ClickException: If data sources are being indexed, or if the database cannot be queried.

    """
    try:
        names = db.indexing_data_sources()
    except (psycopg.Error, PostgresClusterError) as e:
        msg = f"Unable to check the data sources being indexed: {e}. Use --ignore-indexations to upgrade without this check."
        raise click.ClickException(msg) from e
    if names:
        msg = (
            f"Data sources are being indexed: {', '.join(names)}. Stopping kbot would interrupt their indexation, "
            "and they would show as failed after the upgrade. Wait for the indexation to end, or use --ignore-indexations."
        )
        raise click.ClickException(msg)


def _check_legacy_upgrade_options(
    old_label: str,
    installer_path: Path,
    *,
    product: str | None,
    version: str | None,
    bundle: str | None,
    branch: str | None,
    backup_file: str | None,
    no_backup: bool,
    from_dump: Path | None,
) -> None:
    """Check the 'upgrade' options can upgrade an installation older than kbot 2026.01.

    Args:
        old_label: Installed kbot version, e.g. '2025.03'.
        installer_path: Installer directory.
        product: '-p/--product' value.
        version: '-v/--version' value.
        bundle: '-b/--bundle' value.
        branch: '-B/--branch' value.
        backup_file: '--backup-file' value.
        no_backup: '--no-backup' flag.
        from_dump: '--from-dump' file.

    Raises:
        click.UsageError: If an option is not supported or missing.

    """
    _check_dump_options(backup_file, no_backup=no_backup, from_dump=from_dump)
    if bundle:
        msg = f"'-b/--bundle' is not supported when upgrading kbot {old_label}: give '-p/--product' and '-v/--version'."
        raise click.UsageError(msg)
    if branch:
        msg = f"'-B/--branch' is not supported when upgrading kbot {old_label}: every product is downloaded again."
        raise click.UsageError(msg)
    if not (product and version):
        msg = f"Options '-p/--product' and '-v/--version' are required to upgrade kbot {old_label}."
        raise click.UsageError(msg)
    try:
        target = Version.parse(version.removesuffix("-dev"))
    except ValueError:
        target = Version.empty()
    if target < KBOT_2026_01:
        msg = f"Upgrading kbot {old_label} requires version 2026.01 or later, not '{version}'."
        raise click.UsageError(msg)
    if no_backup and from_dump is None:
        msg = (
            f"'--no-backup' requires '--from-dump' when upgrading kbot {old_label}: "
            "the database is restored from a dump."
        )
        raise click.UsageError(msg)
    if product not in {p.name for p in InstallerService(installer_path).load_products_from_disk()}:
        msg = f"Product '{product}' is not installed in '{installer_path}'."
        raise click.UsageError(msg)


def _check_dump_options(backup_file: str | None, *, no_backup: bool, from_dump: Path | None) -> None:
    """Check '--from-dump' is not combined with the options backing up the current database.

    Args:
        backup_file: '--backup-file' value.
        no_backup: '--no-backup' flag.
        from_dump: '--from-dump' file.

    Raises:
        click.UsageError: If '--from-dump' is combined with '--backup-file' or '--no-backup'.

    """
    if from_dump is not None and (backup_file or no_backup):
        msg = "Option '--from-dump' cannot be combined with '--backup-file' or '--no-backup'."
        raise click.UsageError(msg)


def _copy_site_products(previous_installer: Path, installer_path: Path) -> list[str]:
    """Copy the site products of the previous installer into the new one.

    Sites are local products, found in no repository: they cannot be downloaded
    again. Symlinked ones are linked again to the same target.

    Args:
        previous_installer: Installer directory moved aside.
        installer_path: New installer directory, created here.

    Returns:
        The names of the copied products' folders.

    """
    installer_path.mkdir(parents=True)
    copied: list[str] = []
    for path, product in InstallerService(previous_installer).load_product_dirs():
        if product.type != "site":
            continue
        click.echo(f"Copying site product '{product.name}'...")
        target = installer_path / path.name
        if path.is_symlink():
            target.symlink_to(path.readlink())
        else:
            shutil.copytree(path, target, symlinks=True)
        copied.append(path.name)
    return copied


def _check_upgrade_options(
    installer_path: Path,
    product: str | None,
    version: str | None,
    bundle: str | None,
    backup_file: str | None,
    *,
    branch: str | None,
    no_backup: bool,
    from_dump: Path | None = None,
) -> None:
    """Check the 'upgrade' options select exactly one target.

    Args:
        installer_path: Installer directory; a 'bundle.json' marks a bundle install.
        product: '-p/--product' value.
        version: '-v/--version' value.
        bundle: '-b/--bundle' value.
        branch: '-B/--branch' value.
        backup_file: '--backup-file' value.
        no_backup: '--no-backup' flag.
        from_dump: '--from-dump' file.

    Raises:
        click.UsageError: If the options are inconsistent or incomplete.

    """
    bundle_installed = (installer_path / LOCAL_BUNDLE_FILE_NAME).is_file()
    if backup_file and no_backup:
        msg = "Options '--backup-file' and '--no-backup' are mutually exclusive."
        raise click.UsageError(msg)
    _check_dump_options(backup_file, no_backup=no_backup, from_dump=from_dump)
    if branch and not version:
        msg = "Option '-B/--branch' requires '-v/--version'."
        raise click.UsageError(msg)
    if bundle and (product or version):
        msg = (
            "'-b/--bundle' names the exact bundle to upgrade to: "
            "do not combine it with '-p/--product' or '-v/--version'."
        )
        raise click.UsageError(msg)
    if bundle:
        return
    if bundle_installed and product:
        msg = (
            f"'{installer_path}' was installed from a bundle: "
            "upgrade it with '-v/--version' or '-b/--bundle', without '-p/--product'."
        )
        raise click.UsageError(msg)
    if bundle_installed and not version:
        msg = "Option '-v/--version' is required."
        raise click.UsageError(msg)
    if not bundle_installed and not (product and version):
        msg = "Options '-p/--product' and '-v/--version' are required to upgrade a product installation."
        raise click.UsageError(msg)


def _resolve_upgrade_backup_path(
    installer_path: Path,
    backup_file: str | None,
    *,
    no_backup: bool,
    yes: bool,
) -> Path | None:
    """Choose the file the database is backed up into before upgrading.

    Args:
        installer_path: Installer directory holding the default backup file.
        backup_file: '--backup-file' value.
        no_backup: '--no-backup' flag.
        yes: '-y/--yes' flag: use the default file without asking.

    Returns:
        The absolute backup file, or None to skip the backup.

    """
    default_backup = installer_path / f"backup_{datetime.now().astimezone():%Y%m%d_%H%M%S}.sql"
    backup: str | Path | None
    if no_backup:
        backup = None
    elif backup_file:
        backup = backup_file
    elif yes:
        backup = default_backup
    elif click.confirm("Back up the database before upgrading?", default=True):
        backup = click.prompt("Backup file", default=str(default_backup))
    else:
        backup = None
    return None if backup is None else Path(backup).expanduser().resolve()


def _run_upgrade(
    upgradable: InstallerUpgradable,
    installer_path: Path,
    workarea_path: Path,
    backup_path: Path | None,
    *,
    db_port: int,
    db_user: str,
    db_password: str,
    db_name: str,
    skip_python_requirements: bool,
    with_load: bool,
    with_learn: bool,
    from_dump: Path | None,
) -> None:
    """Run the 'upgrade' steps once the installer has been checked.

    Args:
        upgradable: Checked installer upgrade.
        installer_path: Installer directory.
        workarea_path: Workarea directory.
        backup_path: File to back up the database into, or None to skip the backup.
        db_port: Postgres port, to rebuild the internal database.
        db_user: Postgres user, to rebuild the internal database.
        db_password: Postgres password, to rebuild the internal database.
        db_name: Postgres database name, to rebuild the internal database.
        skip_python_requirements: Whether to skip installing the products' python requirements.
        with_load: Whether to run 'kbot.sh load' after the database upgrade.
        with_learn: Whether to run 'kbot.sh learn' after loading.
        from_dump: Dump to restore instead of keeping (or rebuilding) the current database.

    """
    # Stopped first: indexations or conversations writing during the dump would leave it inconsistent.
    _stop_kbot(workarea_path)
    if backup_path is not None:
        run_workarea_script(workarea_path, "pg.sh", "start")
        click.echo(f"Backing up database to '{backup_path}'...")
        run_workarea_script(workarea_path, "dump_db.sh", "-f", str(backup_path))

    outcome = upgradable.apply()
    if outcome.added:
        click.echo(f"Added products: {', '.join(outcome.added)}")
    if outcome.removed:
        click.echo(f"Removed products: {', '.join(outcome.removed)}")
    if outcome.moved_dir is not None:
        click.echo(f"Removed git working copies moved to '{outcome.moved_dir}'.")

    installable = build_workarea(installer_path=installer_path, workarea_path=workarea_path)
    WorkareaUpdatable(installable=installable, mode=UpdatableName.REPAIR)()

    # Before the database step: patch scripts may import the new requirements.
    if not skip_python_requirements:
        install_product_python_requirements(installer_path)

    if from_dump is not None:
        prepend_thirdparty_ld_library_path(installer_path)
        db = create_database(
            db_host=None,
            db_port=db_port,
            db_user=db_user,
            password=db_password,
            db_name=db_name,
            workarea_path=workarea_path,
            pg_dir=_resolve_pg_dir(installer_path),
        )
        _restore_database(db, from_dump, workarea_path)
    else:
        _rebuild_database_on_pg_major_change(
            installer_path,
            workarea_path,
            backup_path,
            db_port=db_port,
            db_user=db_user,
            db_password=db_password,
            db_name=db_name,
        )

    _upgrade_database_content(installer_path, workarea_path, with_load=with_load, with_learn=with_learn)
    run_kbot_command(workarea_path, "restart")


def _rebuild_database_on_pg_major_change(
    installer_path: Path,
    workarea_path: Path,
    backup_path: Path | None,
    *,
    db_port: int,
    db_user: str,
    db_password: str,
    db_name: str,
) -> None:
    """Rebuild the internal database when the new 3rdparty ships another PostgreSQL major version.

    PostgreSQL does not start on a data directory initialized by another major
    version, and the binaries of the previous one are gone with the previous
    3rdparty: the database can only be rebuilt from the backup taken before
    upgrading. Nothing is done for an external database (no '<workarea>/var/db').

    Args:
        installer_path: Installer directory, holding the new 3rdparty.
        workarea_path: Workarea directory, holding the internal database.
        backup_path: Backup taken before upgrading, or None if skipped.
        db_port: Postgres port.
        db_user: Postgres user.
        db_password: Postgres password.
        db_name: Postgres database name.

    Raises:
        RuntimeError: If the database must be rebuilt but no backup was taken.
        TypeError: If the database built for the workarea is not the internal one.

    """
    pg_version = resolve_pg_version(installer_path)
    if pg_version is None:
        return
    prepend_thirdparty_ld_library_path(installer_path)
    db = create_database(
        db_host=None,
        db_port=db_port,
        db_user=db_user,
        password=db_password,
        db_name=db_name,
        workarea_path=workarea_path,
        pg_dir=_resolve_pg_dir(installer_path),
    )
    if not isinstance(db, InternalDatabase):
        msg = f"Expected the internal database backend, got '{type(db).__name__}'."
        raise TypeError(msg)

    data_version = db.data_major_version()
    if data_version is None or data_version == major_version(pg_version):
        return

    pg_data = workarea_path / "var" / "db"
    if backup_path is None:
        msg = (
            f"'{pg_data}' was created by PostgreSQL {data_version}, which PostgreSQL {pg_version} "
            "cannot start, and '--no-backup' was given: there is no backup to rebuild it from. "
            f"Move '{pg_data}' aside, create a new cluster and load your own dump with 'bin/restore_db.sh'."
        )
        raise RuntimeError(msg)

    previous_data = _previous_data_dir(pg_data, data_version)
    click.echo(
        f"PostgreSQL {data_version} -> {pg_version}: rebuilding the database from '{backup_path}' "
        f"(previous data directory moved to '{previous_data}')..."
    )
    db.rebuild_from_backup(backup_path, previous_data)


# 'Load.py' object selection flags, in its own '--help' order: (short option, long option, help).
# The click parameter name derived from the long option is forwarded back as that long option.
# 'Load.py' '-w' ('--workflow') has no short form here: '-w' is '--workarea-dir'.
_LOAD_OBJECT_OPTIONS: tuple[tuple[str | None, str, str], ...] = (
    ("-l", "--labels", "Load the labels."),
    ("-i", "--intentions", "Load the intentions."),
    ("-v", "--datasets", "Load the datasets."),
    ("-c", "--classifiers", "Load the classifiers."),
    ("-r", "--reports", "Load the reports."),
    ("-p", "--profiles", "Load the identity and access management (users, roles, permissions)."),
    ("-m", "--message", "Load the messages (localizations)."),
    ("-s", "--search", "Load the knowledge bases, data sources and search contexts."),
    ("-e", "--entity", "Load the entities."),
    (None, "--workflow", "Load the workflows."),
    ("-a", "--application", "Load the applications."),
    (None, "--themes", "Load the themes."),
    ("-d", "--dashboard", "Load the dashboards."),
    ("-g", "--agentic", "Load the assistants and agents."),
    ("-t", "--tools", "Load the agentic tools."),
    ("-k", "--skills", "Load the agentic skills."),
    ("-b", "--connections", "Load the connections."),
    ("-M", "--mcp-configurations", "Load the MCP configurations."),
    ("-u", "--automations", "Load the automations."),
    (None, "--widget", "Load the widgets."),
)


def _load_object_options(func: Callable[..., None]) -> Callable[..., None]:
    """Add the '_LOAD_OBJECT_OPTIONS' flags to a click command."""
    for short_option, long_option, help_text in reversed(_LOAD_OBJECT_OPTIONS):
        declarations = (short_option, long_option) if short_option else (long_option,)
        func = click.option(*declarations, is_flag=True, default=False, help=help_text)(func)
    return func


@cli.command(name="load")
@click.option(
    "-w",
    "--workarea-dir",
    type=click.Path(),
    default=lambda: str(Path.home() / "dev" / "work"),
    help="Workarea directory (default: $HOME/dev/work)",
)
@_load_object_options
@click.option(
    "--products",
    multiple=True,
    help="Only load objects from this product (repeatable). Default: all the workarea products.",
)
@click.option(
    "--with-customer",
    is_flag=True,
    default=False,
    help="Include customer/site products (default: exclude them).",
)
def load(
    workarea_dir: str,
    *,
    products: tuple[str, ...] = (),
    with_customer: bool = False,
    **objects: bool,
) -> None:
    """Load data from the products' configuration files into a workarea's database.

    Runs the installed workarea's own 'bin/core.sh load' (i.e. 'Load.py') with
    the given options. Without object flags, every kind of object is loaded.

    \b
    Examples:
        kbot-installer load -w ~/dev/work
        kbot-installer load -w ~/dev/work --profiles
        kbot-installer load -l -i --products jira --products ithd
        kbot-installer load --workflow --with-customer

    """
    options = [f"--{name.replace('_', '-')}" for name, selected in objects.items() if selected]
    if products:
        options += ["--products", *products]
    if with_customer:
        options.append("--with-customer")

    try:
        run_kbot_load(Path(workarea_dir), *options)
        click.echo("Load completed successfully.")

    except Exception as e:
        click.echo(f"Error loading data: {e}", err=True)
        raise click.Abort from e


@cli.command(name="learn")
@click.option(
    "-w",
    "--workarea-dir",
    type=click.Path(),
    default=lambda: str(Path.home() / "dev" / "work"),
    help="Workarea directory (default: $HOME/dev/work)",
)
def learn(workarea_dir: str) -> None:
    """Train ML models for a workarea.

    Runs the installed workarea's own 'bin/kbot.sh learn'.

    \b
    Examples:
        kbot-installer learn -w ~/dev/work

    """
    try:
        run_kbot_command(Path(workarea_dir), "learn")
        click.echo("Learn completed successfully.")

    except Exception as e:
        click.echo(f"Error learning models: {e}", err=True)
        raise click.Abort from e


@cli.command(name="set-admin-password")
@click.option(
    "-i",
    "--installer-dir",
    type=click.Path(),
    default=lambda: str(Path.home() / "dev" / "installer"),
    help="Installer directory (default: $HOME/dev/installer)",
)
@click.option(
    "--db-host",
    type=str,
    default=None,
    help="Postgres hostname or IP (default: localhost, i.e. the internal database).",
)
@click.option(
    "--db-port",
    type=int,
    default=5432,
    show_default=True,
    help="Postgres port.",
)
@click.option(
    "--db-user",
    type=str,
    default="kbot_db_user",
    show_default=True,
    help="Postgres user.",
)
@click.option(
    "--db-password",
    type=str,
    default=None,
    help="Postgres password (default: 'kbot_db_pwd').",
)
@click.option(
    "--db-name",
    type=str,
    default="kbot_db",
    show_default=True,
    help="Postgres database name.",
)
@click.option(
    "--no-admin-password",
    is_flag=True,
    default=False,
    help="Generate a random kbot admin password instead of reading 'KBOT_ADMIN_PASSWORD'.",
)
def set_admin_password_command(
    installer_dir: str,
    *,
    db_host: str | None = None,
    db_port: int = 5432,
    db_user: str = "kbot_db_user",
    db_password: str | None = None,
    db_name: str = "kbot_db",
    no_admin_password: bool = False,
) -> None:
    """Set the kbot 'admin' user's password in the database.

    Reads the password from 'KBOT_ADMIN_PASSWORD', or generates and displays a
    random one with '--no-admin-password'. The data must already be loaded
    (see 'load'), since only the existing 'admin' user is updated.

    \b
    Examples:
        KBOT_ADMIN_PASSWORD='secret' kbot-installer set-admin-password
        kbot-installer set-admin-password --no-admin-password --db-host db.example.com

    """
    admin_password, generated_admin_password = resolve_admin_password(no_password=no_admin_password)
    password, _ = resolve_db_password(db_password, no_password=False)

    try:
        set_admin_password(
            _app_db_settings(
                db_host=db_host,
                db_port=db_port,
                db_user=db_user,
                db_password=password,
                db_name=db_name,
                pg_dir=_resolve_pg_dir(Path(installer_dir)),
            ),
            admin_password,
        )
        if generated_admin_password is not None:
            click.echo(f"Generated kbot admin password: {generated_admin_password}")
        click.echo("Admin password set successfully.")

    except click.UsageError:
        raise
    except Exception as e:
        click.echo(f"Error setting admin password: {e}", err=True)
        raise click.Abort from e


@cli.command(
    name="uninstall",
    short_help="Stop a workarea and remove its files; 'var/' and the database are kept unless asked.",
)
@click.option(
    "-i",
    "--installer-dir",
    type=click.Path(),
    default=lambda: str(Path.home() / "dev" / "installer"),
    help="Installer directory (default: $HOME/dev/installer)",
)
@click.option(
    "-w",
    "--workarea-dir",
    type=click.Path(),
    default=lambda: str(Path.home() / "dev" / "work"),
    help="Workarea directory (default: $HOME/dev/work)",
)
@click.option(
    "--db-host",
    type=str,
    default=None,
    help="Postgres hostname or IP of an external database. When unset, the internal database is removed.",
)
@click.option(
    "--db-port",
    type=int,
    default=5432,
    show_default=True,
    help="Postgres port.",
)
@click.option(
    "--db-user",
    type=str,
    default="kbot_db_user",
    show_default=True,
    help="Postgres user.",
)
@click.option(
    "--db-password",
    type=str,
    default=None,
    help="Postgres password (default: 'kbot_db_pwd').",
)
@click.option(
    "--db-name",
    type=str,
    default="kbot_db",
    show_default=True,
    help="Postgres database name.",
)
@click.option(
    "--backup-file",
    type=click.Path(),
    default=None,
    help=(
        "Dump the database into this file before removing it (no backup when unset). "
        "A directory gets a 'dump_<YYYYmmdd_HHMMSS>.sql' file; it must be outside the workarea."
    ),
)
@click.option(
    "--drop-db",
    is_flag=True,
    default=False,
    help=(
        "Also delete the database: the internal one ('var/db') or, with --db-host, "
        "every object owned by --db-user in the external database."
    ),
)
@click.option(
    "--purge-var",
    is_flag=True,
    default=False,
    help="Also delete 'var/' (indexed files, caches, models...), except the internal database 'var/db' (see --drop-db).",
)
@click.option(
    "--all",
    "all_",
    is_flag=True,
    default=False,
    help="Delete everything, same as --drop-db --purge-var: the workarea directory itself is removed.",
)
@click.option(
    "-y",
    "--yes",
    is_flag=True,
    default=False,
    help="Do not ask for confirmation.",
)
def uninstall(
    installer_dir: str,
    workarea_dir: str,
    *,
    db_host: str | None = None,
    db_port: int = 5432,
    db_user: str = "kbot_db_user",
    db_password: str | None = None,
    db_name: str = "kbot_db",
    backup_file: str | None = None,
    drop_db: bool = False,
    purge_var: bool = False,
    all_: bool = False,
    yes: bool = False,
) -> None:
    """Uninstall a kbot workarea: stop its services, then remove its files.

    Runs 'bin/kbot.sh stop', then dumps the database into '--backup-file'
    (only when given). By default, the workarea files are removed except
    'var/' (indexed files, caches, models and the internal database 'var/db',
    whose server is stopped), so that a new installation can reuse them
    ('install --from-dump'). The options can be combined:
    '--drop-db' also deletes the database (the internal cluster 'var/db', or,
    with '--db-host', every object owned by '--db-user' in the external
    database), '--purge-var' also deletes 'var/' except 'var/db', and '--all'
    (both) removes the workarea directory itself, like the legacy
    'uninstall.sh'. Nothing is removed if the backup fails.

    \b
    Examples:
        kbot-installer uninstall -w ~/dev/work
        kbot-installer uninstall -w ~/dev/work --drop-db --backup-file ~
        kbot-installer uninstall -w ~/dev/work --all --backup-file ~/backups/kbot.sql
        kbot-installer uninstall -w ~/dev/work --db-host db.example.com --db-password secret --drop-db -y

    """
    installer_path = Path(installer_dir)
    workarea_path = Path(workarea_dir)
    drop_db = drop_db or all_
    purge_var = purge_var or all_
    whole = drop_db and purge_var

    _check_kbot_workarea(workarea_path)

    backup_path = None if backup_file is None else _resolve_backup_path(Path(backup_file), workarea_path)

    if db_host:
        db_description = f"all objects owned by '{db_user}' in the external database '{db_name}' on '{db_host}'"
    else:
        db_description = f"the internal database under '{workarea_path / 'var' / 'db'}'"
    _announce_uninstall(workarea_path, db_description, backup_path, drop_db=drop_db, purge_var=purge_var)
    if not yes:
        click.confirm("Continue with uninstallation?", abort=True)

    password, _ = resolve_db_password(db_password, no_password=False)
    pg_dir = _resolve_pg_dir(installer_path)
    prepend_thirdparty_ld_library_path(installer_path)

    try:
        db = create_database(
            db_host=db_host,
            db_port=db_port,
            db_user=db_user,
            password=password,
            db_name=db_name,
            workarea_path=workarea_path,
            pg_dir=pg_dir,
        )

        # Stopped first: indexations or conversations writing during the dump would leave it inconsistent.
        _stop_kbot(workarea_path)
        if backup_path is not None:
            click.echo(f"Backing up database to '{backup_path}'...")
            if not db.backup(backup_path):
                click.echo("Warning: no database found, nothing to back up.", err=True)

        if drop_db:
            click.echo("Removing database...")
            db.destroy()
        elif isinstance(db, InternalDatabase):
            click.echo("Stopping the internal database...")
            db.stop()

        _remove_workarea_files(workarea_path, whole=whole, purge_var=purge_var)
        click.echo("Uninstallation completed successfully.")

    except Exception as e:
        click.echo(f"Error uninstalling workarea: {e}", err=True)
        raise click.Abort from e


def _announce_uninstall(
    workarea_path: Path,
    db_description: str,
    backup_path: Path | None,
    *,
    drop_db: bool,
    purge_var: bool,
) -> None:
    """Show what 'uninstall' removes and keeps.

    Args:
        workarea_path: Workarea about to be uninstalled.
        db_description: Description of the database.
        backup_path: File the database is backed up into, or None.
        drop_db: Whether the database is removed.
        purge_var: Whether 'var/' is removed (except 'var/db').

    """
    click.echo(f"About to uninstall the workarea '{workarea_path}':")
    click.echo("  - stop its services;")
    if drop_db and purge_var:
        click.echo("  - remove the workarea directory entirely, including all its configuration files;")
    elif purge_var:
        click.echo("  - remove its files, 'var/' included, except the internal database 'var/db';")
    else:
        click.echo("  - remove its files, except 'var/' (indexed files, caches, models, internal database);")
    click.echo(f"  - {'remove' if drop_db else 'keep'} {db_description}.")
    if backup_path is None:
        click.echo("The database will NOT be backed up (use --backup-file to keep a dump).")
    else:
        click.echo(f"The database will first be backed up to '{backup_path}'.")


def _remove_workarea_files(workarea_path: Path, *, whole: bool, purge_var: bool) -> None:
    """Remove the workarea directory, or its files except 'var/' (or except 'var/db' with `purge_var`).

    Args:
        workarea_path: Workarea directory.
        whole: Whether to remove the directory itself.
        purge_var: Whether to also remove 'var/', except 'var/db'.

    """
    if whole:
        click.echo(f"Removing workarea directory '{workarea_path}'...")
        shutil.rmtree(workarea_path)
        return
    click.echo(f"Removing workarea files from '{workarea_path}', except 'var/'...")
    clear_workarea(workarea_path, keep={"var"})
    var_path = workarea_path / "var"
    if purge_var and var_path.is_dir():
        click.echo(f"Removing '{var_path}', except 'var/db'...")
        clear_workarea(var_path, keep={"db"})


@cli.command(name="list")
@click.option(
    "--tree",
    is_flag=True,
    help="Show products as dependency tree",
)
@click.option(
    "-i",
    "--installer-dir",
    type=click.Path(),
    default=lambda: str(Path.home() / "dev" / "installer"),
    help="Installer directory (default: $HOME/dev/installer)",
)
@click.option(
    "-v",
    "--verbose",
    is_flag=True,
    help="Show all subtrees even if already displayed (default: hide redundant subtrees)",
)
def list_products(*, tree: bool = False, installer_dir: str, verbose: bool = False) -> None:
    """List installed kbot products.

    This command displays a list of all products that are currently installed
    in the installer directory, including their versions and status.
    Use '--tree' to show them as a dependency tree.
    """
    try:
        service = InstallerService(installer_dir)
        # Check if installer directory exists
        if not Path(installer_dir).exists():
            click.echo("Installer directory does not exist. No products installed.")
            return

        # List the installed products
        output = service.list_products(as_tree=tree, verbose=verbose)
        click.echo(output)

    except Exception as e:
        click.echo(f"Error listing products: {e}", err=True)
        raise click.Abort from e


@cli.command(name="version", short_help="Show the bundle version of an installation.")
@click.option(
    "--deps",
    is_flag=True,
    help="Also show the installed products as a dependency tree, with their version and commit.",
)
@click.option(
    "-i",
    "--installer-dir",
    type=click.Path(),
    default=lambda: str(Path.home() / "dev" / "installer"),
    help="Installer directory (default: $HOME/dev/installer)",
)
def show_version(*, deps: bool = False, installer_dir: str) -> None:
    """Show the version of the bundle an installer directory was installed from.

    Prints 'Bundle: <name> <version>' from the installer directory's bundle.json.
    Use '--deps' to also show the installed products as the dependency tree of
    'list --tree', each with its version, commit and origin
    ('<version> @ <commit> [<origin> <branch>]').
    """
    try:
        if not Path(installer_dir).exists():
            click.echo("Installer directory does not exist. No products installed.")
            return
        service = InstallerService(installer_dir)
        bundle = service.installed_bundle()
        if bundle is None:
            click.echo(f"No bundle: '{installer_dir}' was not installed from a bundle.")
        else:
            click.echo(f"Bundle: {bundle.name} {bundle.version.to_json_str()}")
        if deps:
            click.echo(service.render_version_tree())
    except Exception as e:
        click.echo(f"Error reading version: {e}", err=True)
        raise click.Abort from e
