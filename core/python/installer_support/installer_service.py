"""InstallerService for listing installed products."""

from pathlib import Path

from downloadable.bundle_downloadable import LOCAL_BUNDLE_FILE_NAME
from downloadable.product_downloadable import ProductDownloadable
from git.versioner.base import VersionerBase
from git.versioner.errors import VersionerError
from git.versioner.factory import add_versioner
from installable.dependency_graph import DependencyGraph
from installable.renderer import DependencyTreeRenderer
from installer_support.installation_table import InstallationTable
from utils.bundle import Bundle
from utils.Logger import logger
from utils.product.product import Product

log = logger.get_package_logger("installer_support")


class InstallerService:
    """Service for inspecting kbot products in the installer directory.

    Product and bundle downloads are handled by the ``downloadable`` package;
    this service only reads already-downloaded products from disk to support
    the ``list`` CLI command.

    Attributes:
        installer_dir: Path to the installer directory.

    """

    def __init__(
        self,
        installer_dir: str | Path,
        *,
        verbose: bool = False,
    ) -> None:
        """Initialize the installer service.

        Args:
            installer_dir: Path to the installer directory.
            verbose: When True, show detailed output.

        """
        self.installer_dir = Path(installer_dir)
        self.verbose = verbose
        self.installation_table = InstallationTable(verbose=verbose)

    def list_products(self, *, as_tree: bool = False, verbose: bool = False) -> str:
        """List products installed in the installer directory.

        Args:
            as_tree: Whether to render products as a dependency tree.
            verbose: Show all subtrees even if already displayed.

        Returns:
            Formatted string listing the installed products.

        """
        log.info("Listing installed products (tree: %s)", as_tree)

        products = self.load_products_from_disk()
        if not products:
            return "No products installed."

        if as_tree:
            graph = DependencyGraph(products)
            renderer = DependencyTreeRenderer()
            return renderer.render_uv_tree_style(graph, verbose=verbose)

        lines = ["Installed products:", "=================="]
        for product in products:
            lines.append(f"- {product.name} ({product.type})")
            if product.parent_names:
                lines.append(f"  Dependencies: {', '.join(product.parent_names)}")
        return "\n".join(lines)

    def get_installation_table(self) -> InstallationTable:
        """Return the installation results table.

        Returns:
            InstallationTable containing installation results.

        """
        return self.installation_table

    def installed_bundle(self) -> Bundle | None:
        """Read the bundle the installer directory was installed from.

        Returns:
            The bundle described by ``bundle.json``, or None if the installer
            directory holds no ``bundle.json``.

        """
        path = self.installer_dir / LOCAL_BUNDLE_FILE_NAME
        if not path.is_file():
            return None
        return Bundle.from_json(path.read_text(encoding="utf-8"))

    def render_version_tree(self) -> str:
        """Render the installed products as a dependency tree with their version and commit.

        Returns:
            The tree of ``list --tree``, each product's first line followed by
            ``<version> @ <commit> [<origin> <branch>]``, or a message when no
            product is installed.

        """
        entries = self.load_product_dirs()
        if not entries:
            return "No products installed."
        versioner = add_versioner(name="dulwich")
        labels = {product.name: _version_label(path, product, versioner) for path, product in entries}
        graph = DependencyGraph([product for _, product in entries])
        return DependencyTreeRenderer().render_uv_tree_style(graph, labels=labels)

    def load_products_from_disk(self) -> list[Product]:
        """Load Product objects from the installer directory.

        Each immediate subdirectory holding a ``description.xml`` is loaded as a
        product; a sibling ``description.json`` is merged when present.

        Returns:
            The products discovered in the installer directory.

        """
        return [product for _, product in self.load_product_dirs()]

    def load_product_dirs(self) -> list[tuple[Path, Product]]:
        """Load products from the installer directory along with their folder.

        Each immediate subdirectory holding a ``description.xml`` is loaded as a
        product; a sibling ``description.json`` is merged when present. The
        folder name may differ from the product name.

        Returns:
            ``(folder, product)`` pairs sorted by folder path.

        """
        entries: list[tuple[Path, Product]] = []
        if not self.installer_dir.exists():
            return entries

        for item in sorted(self.installer_dir.iterdir()):
            description_xml = item / "description.xml"
            if not item.is_dir() or not description_xml.exists():
                continue
            try:
                product = Product.from_xml_file(description_xml)
                description_json = item / "description.json"
                if description_json.exists():
                    product = Product.merge(
                        product, Product.from_json_file(description_json)
                    )
            except Exception as e:
                log.debug("Failed to load product from %s: %s", item, e)
                continue
            entries.append((item, product))

        return entries


def _version_label(path: Path, product: Product, versioner: VersionerBase) -> str:
    """Describe the version, commit and origin of an installed product.

    A git working copy (in place or behind a symlink) gives its checked-out
    branch and HEAD; otherwise the build details of ``description.json`` are used.

    Args:
        path: Folder of the product in the installer directory.
        product: Product loaded from that folder.
        versioner: Versioner reading the git HEAD of working copies.

    Returns:
        ``<version> @ <commit, 10 characters> [<origin> <branch>]``, unknown parts left out.

    """
    origin = ProductDownloadable.local_copy_kind(path) or "storage"
    branch = commit = ""
    if (path / ".git").exists():
        try:
            branch = versioner.describe_head(path)
            commit = versioner.head_commit_id(path)
        except VersionerError as e:
            log.warning("Cannot read the git HEAD of '%s': %s", path, e)
            branch = commit = ""
    elif product.build:
        branch, commit = product.build.branch, product.build.commit
    where = " ".join(part for part in (origin, branch) if part)
    parts = (product.version.to_json_str(), f"@ {commit[:10]}" if commit else "", f"[{where}]")
    return " ".join(part for part in parts if part)
