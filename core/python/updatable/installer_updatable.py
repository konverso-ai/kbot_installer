"""InstallerUpdatable: update the products of an installer directory in place.

Git working copies are checked out on the branch of their product version and
pulled. The other products are refreshed from storage: a bundle install moves to
the latest bundle of the same name and ``major.minor``, any other install
downloads the latest artifact of each product's build branch, unless the
description published next to it shows the installed commit. Products left
unchanged are reported as up to date.

Without a bundle, the parents the products declare and the installer directory
lacks are then downloaded from storage. Products another product required
before the update and none requires after it are removed, unless the new
bundle lists them.
"""

from __future__ import annotations

import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from downloadable.bundle_downloadable import (
    LOCAL_BUNDLE_FILE_NAME,
    BundleDownloadable,
    find_latest_bundle_name,
)
from downloadable.product_downloadable import (
    LOCAL_BUILD,
    LOCAL_GIT_WORKING_COPY,
    LOCAL_SYMLINK,
    ProductDownloadable,
)
from git.provider.errors import ProviderError
from git.provider.factory import build_configured_storage, build_storage_provider
from git.versioner.errors import DetachedHeadError, VersionerError
from git.versioner.factory import add_versioner_for_repository_remote
from installer_support.installation_table import InstallationTable
from installer_support.installer_service import InstallerService
from installer_support.installer_utils import version_to_branch
from utils.bundle import Bundle
from utils.Logger import logger
from utils.product.build import Build
from utils.product.product import Product

if TYPE_CHECKING:
    from collections.abc import Iterable

    from git.provider.storage_provider import StorageProvider
    from git.versioner.base import VersionerBase
    from storage.base import StorageBackendEnum

log = logger.get_package_logger("updatable")

_GIT_PROVIDER_NAME = "git"
_STORAGE_PROVIDER_NAME = "storage"
_MAX_LISTED_CHANGES = 5


def _branch_candidates(product: Product) -> list[str]:
    """Return the branches a git working copy of product may be checked out on.

    Args:
        product: Product described by the working copy.

    Returns:
        The dev then prod release branches of the product version, or an empty
        list when the product has no version.

    """
    version = product.version.to_json_str()
    if not version:
        return []
    return list(dict.fromkeys([version_to_branch(version, "dev"), version_to_branch(version, "prod")]))


def _select_target_branch(versioner: VersionerBase, path: Path, product: Product, current: str | None) -> str:
    """Choose the branch a fetched git working copy must be pulled on.

    The current branch is kept when it is one of the version branches (or when
    the product has no version); otherwise the first version branch existing
    locally or on ``origin`` is chosen.

    Args:
        versioner: Versioner bound to the working copy's remote.
        path: Working copy folder.
        product: Product described by the working copy.
        current: Branch currently checked out, None on a detached HEAD.

    Returns:
        The branch to check out and pull.

    Raises:
        ValueError: If no branch can be chosen.

    """
    candidates = _branch_candidates(product)
    if not candidates:
        if current is None:
            msg = "Detached HEAD and no version in description.xml: cannot choose a branch"
            raise ValueError(msg)
        return current
    if current in candidates:
        return current
    selected = versioner.select_branch(path, candidates)
    if selected is None:
        msg = f"None of the branches {', '.join(candidates)} exists"
        raise ValueError(msg)
    return selected


def format_uncommitted_changes(changed: list[str]) -> str:
    """Describe the uncommitted changes of a git working copy.

    Args:
        changed: Staged and unstaged changed paths.

    Returns:
        ``"Uncommitted changes: a, b"``, listing at most a few paths followed by ``" (+N more)"``.

    """
    message = f"Uncommitted changes: {', '.join(changed[:_MAX_LISTED_CHANGES])}"
    if len(changed) > _MAX_LISTED_CHANGES:
        message += f" (+{len(changed) - _MAX_LISTED_CHANGES} more)"
    return message


def remove_products(installer_path: Path, paths: Iterable[Path], timestamp: str) -> Path | None:
    """Remove product folders no longer needed from an installer directory.

    Symlinked and locally built products are kept, git working copies are moved
    to ``<installer_path>/.removed_<timestamp>/`` and the other folders deleted.

    Args:
        installer_path: Installer directory holding the products.
        paths: Product folders to remove.
        timestamp: Suffix of the folder removed git working copies are moved to.

    Returns:
        The folder removed git working copies were moved to, or None if none was.

    """
    moved_dir: Path | None = None
    for path in paths:
        kind = ProductDownloadable.local_copy_kind(path)
        if kind in (LOCAL_SYMLINK, LOCAL_BUILD):
            log.warning("Keeping %s %s, no longer needed by the target", kind, path.name)
        elif kind == LOCAL_GIT_WORKING_COPY:
            moved_dir = installer_path / f".removed_{timestamp}"
            moved_dir.mkdir(exist_ok=True)
            path.rename(moved_dir / path.name)
            log.info("Moved %s, no longer needed, to %s", path.name, moved_dir)
        else:
            shutil.rmtree(path)
            log.info("Removed %s, no longer needed", path.name)
    return moved_dir


def _required_names(products: Iterable[Product]) -> set[str]:
    """Return the names of the parents the products declare."""
    return {parent for product in products for parent in product.parent_names}


class InstallerUpdatable:
    """Update every product of an installer directory.

    Failures are reported per product in the installation table; the other
    products are still updated.

    Attributes:
        installer_path: Installer directory holding the products.
        storage_backend: Storage backend holding bundles and artifacts.
        verbose: Whether to show skipped products and extra details.
        added: Parents the last call downloaded.
        removed: Product folders the last call removed.
        moved_dir: Folder the last call moved removed git working copies to, if any.

    """

    def __init__(
        self,
        installer_path: Path,
        storage_backend: StorageBackendEnum,
        *,
        verbose: bool = False,
    ) -> None:
        """Bind the updatable to an installer directory and storage backend.

        Args:
            installer_path: Installer directory holding the products.
            storage_backend: Storage backend holding bundles and artifacts.
            verbose: Whether to show skipped products and extra details.

        """
        self.installer_path = installer_path
        self.storage_backend = storage_backend
        self.verbose = verbose
        self._storage_provider: StorageProvider | None = None
        self.added: list[str] = []
        self.removed: list[str] = []
        self.moved_dir: Path | None = None

    def __call__(self) -> list[str]:
        """Update the git working copies, then the storage-backed products, then follow their parents.

        Without a bundle, the missing parents are downloaded. The products
        another product required before the update and none requires after it
        are then removed, unless the new bundle lists them.

        Returns:
            Folder names of the products whose update failed, and names of the
            missing parents that could not be downloaded.

        Raises:
            ValueError: If the installation comes from a bundle and no newer
                bundle descriptor can be resolved or fetched.

        """
        table = InstallationTable(verbose=self.verbose, show_unchanged=True)
        entries = InstallerService(self.installer_path).load_product_dirs()
        table.fit_product_names(path.name for path, _ in entries)
        required_before = _required_names(product for _, product in entries)
        failed: list[str] = []

        for path, product in entries:
            if ProductDownloadable.local_copy_kind(path) == LOCAL_GIT_WORKING_COPY and not self._update_git_repository(
                path, product, table
            ):
                failed.append(path.name)

        listed: set[str] = set()
        if (self.installer_path / LOCAL_BUNDLE_FILE_NAME).exists():
            listed = self._update_bundle(table)
        else:
            for path, product in entries:
                kind = ProductDownloadable.local_copy_kind(path)
                if kind is None and (path / "description.json").exists():
                    if not self._update_storage_artifact(path, product, table):
                        failed.append(path.name)
                elif kind in (LOCAL_SYMLINK, LOCAL_BUILD):
                    table.begin_installation(path.name)
                    table.complete_installation(
                        product_name=path.name,
                        provider_name="local",
                        status="kept",
                        details=f"Kept {kind}",
                    )
            failed.extend(self._download_missing_parents(table))

        self._remove_unrequired_products(required_before, listed)
        return failed

    def _download_missing_parents(self, table: InstallationTable) -> list[str]:
        """Download the parents the installed products declare and the installer directory lacks.

        The parents of the downloaded parents are downloaded too. Each parent is
        tried once per call; a failed one is tried again by the next call.

        Args:
            table: Table the downloads are reported to.

        Returns:
            Names of the parents that could not be downloaded.

        """
        attempted: set[str] = set()
        failed: list[str] = []
        while True:
            products = InstallerService(self.installer_path).load_products_from_disk()
            installed = {product.name for product in products}
            missing: dict[str, Product] = {}
            for product in products:
                for parent in product.parent_names:
                    if parent not in installed and parent not in attempted:
                        missing.setdefault(parent, product)
            if not missing:
                self.added = sorted(attempted & installed)
                return failed
            table.fit_product_names(missing)
            for name, dependent in missing.items():
                attempted.add(name)
                if not self._download_parent(name, dependent, table):
                    failed.append(name)

    def _download_parent(self, name: str, dependent: Product, table: InstallationTable) -> bool:
        """Download a missing parent from storage on the branch of the product declaring it.

        The branch is the build branch of ``dependent``, or the release dev
        branch of its version when it has none (git working copy, local build).

        Args:
            name: Name of the missing parent.
            dependent: Installed product declaring the parent.
            table: Table the download is reported to.

        Returns:
            True on success, False if the parent could not be downloaded.

        """
        path = self.installer_path / name
        table.begin_installation(name)
        if dependent.build and dependent.build.branch:
            branch = dependent.build.branch
        else:
            branch = next(iter(_branch_candidates(dependent)), "")
        if not branch:
            message = f"'{dependent.name}' has no build branch nor version to download it from"
            return self._report_error(table, path, _STORAGE_PROVIDER_NAME, message)
        try:
            if self._storage_provider is None:
                self._storage_provider = build_storage_provider(self.storage_backend)
            ProductDownloadable(
                product=Product(name=name, build=Build(branch=branch)),
                provider=self._storage_provider,
                table=table,
                include_dependencies=False,
            ).download(self.installer_path)
        except (ProviderError, ValueError, OSError) as e:
            return self._report_error(table, path, _STORAGE_PROVIDER_NAME, str(e))
        return True

    def _remove_unrequired_products(self, required_before: set[str], listed: set[str]) -> None:
        """Remove the products another product required before the update and none requires now.

        Products the new bundle lists, symlinked and locally built products are
        kept. The parents only removed products required are removed too.

        Args:
            required_before: Names of the parents the products declared before the update.
            listed: Names of the products the new bundle lists (empty without a bundle).

        """
        remaining = {
            product.name: (path, product) for path, product in InstallerService(self.installer_path).load_product_dirs()
        }
        dropped: list[Path] = []
        while True:
            required = _required_names(product for _, product in remaining.values())
            orphans = [
                name
                for name, (path, _) in remaining.items()
                if name in required_before
                and name not in required
                and name not in listed
                and ProductDownloadable.local_copy_kind(path) not in (LOCAL_SYMLINK, LOCAL_BUILD)
            ]
            if not orphans:
                break
            dropped.extend(remaining.pop(name)[0] for name in orphans)
        if dropped:
            timestamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
            self.moved_dir = remove_products(self.installer_path, dropped, timestamp)
            self.removed = sorted(path.name for path in dropped)

    def _update_git_repository(self, path: Path, product: Product, table: InstallationTable) -> bool:
        """Check out a git working copy on its version branch, then pull it.

        A working copy with staged or unstaged changes is left untouched.

        Args:
            path: Working copy folder.
            product: Product described by the working copy.
            table: Table the outcome is reported to.

        Returns:
            True on success, False if the working copy could not be updated.

        """
        table.begin_installation(path.name)
        try:
            versioner = add_versioner_for_repository_remote(path)
            changed = versioner.status(path).changed
            if changed:
                return self._report_error(table, path, _GIT_PROVIDER_NAME, format_uncommitted_changes(changed))

            versioner.fetch(path)
            try:
                current: str | None = versioner.current_branch(path)
            except DetachedHeadError:
                current = None

            target = _select_target_branch(versioner, path, product, current)

            if target != current:
                versioner.checkout(path, target)
            result = versioner.pull(path, target)
        except (VersionerError, ValueError, OSError) as e:
            return self._report_error(table, path, _GIT_PROVIDER_NAME, str(e))

        if target == current and result.is_fast_forward_noop:
            table.complete_installation(
                product_name=path.name,
                provider_name=_GIT_PROVIDER_NAME,
                status="skipped",
                details=f"{target} already up to date",
            )
        else:
            old_commit = (result.old_commit_id or "")[:10]
            new_commit = (result.new_commit_id or "")[:10]
            table.complete_installation(
                product_name=path.name,
                provider_name=_GIT_PROVIDER_NAME,
                status="success",
                details=f"{target} {old_commit} → {new_commit}",
            )
        return True

    def _update_storage_artifact(self, path: Path, product: Product, table: InstallationTable) -> bool:
        """Replace a storage download with the latest artifact of its build branch.

        The artifact is not downloaded when the description published next to
        it shows the installed commit. Otherwise, the existing folder is kept
        until the new artifact is fully downloaded, and also when it turns out
        to hold the installed commit. It is then moved aside, and restored if
        the new folder cannot be moved into place, so a failure never leaves
        the product missing.

        Args:
            path: Product folder.
            product: Product described by the folder.
            table: Table the outcome is reported to.

        Returns:
            True on success, False if the product could not be updated.

        """
        table.begin_installation(path.name)
        branch = product.build.branch if product.build else ""
        old_commit = product.build.commit if product.build else ""
        try:
            if not branch:
                return self._report_error(table, path, _STORAGE_PROVIDER_NAME, "No build branch in description.json")
            if self._storage_provider is None:
                self._storage_provider = build_storage_provider(self.storage_backend)

            latest_build = self._storage_provider.get_latest_build(path.name, branch)
            if old_commit and latest_build is not None and latest_build.commit == old_commit:
                return self._report_up_to_date(table, path, branch, old_commit)

            # Download next to the products (same filesystem, so rename works);
            # without a top-level description.xml, product discovery ignores it.
            # Cleanup errors (e.g. files of the previous folder still written by
            # running kbot services) must not turn a completed swap into a failure.
            with tempfile.TemporaryDirectory(
                dir=self.installer_path, prefix=".update-", ignore_cleanup_errors=True
            ) as tmp:
                new_dir = Path(tmp) / path.name
                self._storage_provider.clone_and_checkout(path.name, new_dir, branch=branch)
                if not (new_dir / "description.xml").exists():
                    return self._report_error(
                        table, path, _STORAGE_PROVIDER_NAME, "Downloaded archive has no description.xml"
                    )

                new_description = new_dir / "description.json"
                new_build = Product.from_json_file(new_description).build if new_description.exists() else None
                new_commit = new_build.commit if new_build else ""

                # Reached when no description is published next to the archive.
                if new_commit and new_commit == old_commit:
                    return self._report_up_to_date(table, path, branch, old_commit)

                previous_dir = Path(tmp) / f"{path.name}.previous"
                path.rename(previous_dir)
                try:
                    new_dir.rename(path)
                except OSError:
                    previous_dir.rename(path)
                    raise
        except (ProviderError, ValueError, OSError) as e:
            return self._report_error(table, path, _STORAGE_PROVIDER_NAME, str(e))

        table.complete_installation(
            product_name=path.name,
            provider_name=_STORAGE_PROVIDER_NAME,
            status="success",
            details=f"{branch} {old_commit[:10]} → {new_commit[:10]}",
        )
        return True

    @staticmethod
    def _report_up_to_date(table: InstallationTable, path: Path, branch: str, commit: str) -> bool:
        """Record a storage download already at the latest commit of its branch.

        Args:
            table: Table the outcome is reported to.
            path: Product folder.
            branch: Build branch of the product.
            commit: Installed commit.

        Returns:
            Always True, so callers can return it directly.

        """
        table.complete_installation(
            product_name=path.name,
            provider_name=_STORAGE_PROVIDER_NAME,
            status="skipped",
            details=f"{branch} already at {commit[:10]}",
        )
        return True

    def _update_bundle(self, table: InstallationTable) -> set[str]:
        """Install the latest bundle sharing the name and ``major.minor`` of the cached one.

        Args:
            table: Table the bundle products are reported to.

        Returns:
            Names of the products the new bundle lists.

        """
        current = Bundle.from_json((self.installer_path / LOCAL_BUNDLE_FILE_NAME).read_text(encoding="utf-8"))
        latest = find_latest_bundle_name(
            build_configured_storage(self.storage_backend.value, area="bundles"), current.name, current.version
        )
        log.info("Updating bundle %s %s to %s", current.name, current.version.to_json_str(), latest)
        BundleDownloadable(
            storage_name=self.storage_backend,
            name=latest,
            installer_dir=self.installer_path,
            table=table,
        ).download(self.installer_path)
        bundle = Bundle.from_json((self.installer_path / LOCAL_BUNDLE_FILE_NAME).read_text(encoding="utf-8"))
        return {product.name for product in bundle.versions}

    @staticmethod
    def _report_error(table: InstallationTable, path: Path, provider_name: str, message: str) -> bool:
        """Record a failed product update.

        Args:
            table: Table the error is reported to.
            path: Folder of the product that failed.
            provider_name: Provider column of the row.
            message: Error shown in the table.

        Returns:
            Always False, so callers can return it directly.

        """
        log.debug("Failed to update '%s': %s", path, message)
        table.complete_installation(
            product_name=path.name,
            provider_name=provider_name,
            status="error",
            error_message=message,
        )
        return False
