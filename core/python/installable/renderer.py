"""DependencyTreeRenderer class for visualizing dependency trees."""

from collections.abc import Mapping

from installable.dependency_graph import DependencyGraph

# Indent added under a node according to its own connector (none for a root).
_CONTINUATION = {"└── ": "    ", "├── ": "│   "}


class DependencyTreeRenderer:
    """Renders dependency trees in various formats.

    Supports multiple rendering styles:
    - UV tree style (like `uv tree`)
    - File tree style (like directory structure)
    - Custom tree styles
    """

    def __init__(self) -> None:
        """Initialize the renderer."""
        self._visited: set[str] = set()
        self._path: set[str] = set()

    def render_uv_tree_style(
        self,
        graph: DependencyGraph,
        *,
        verbose: bool = False,
        labels: Mapping[str, str] | None = None,
    ) -> str:
        """Render dependency tree in UV tree style.

        Args:
            graph: DependencyGraph to render.
            verbose: Show all subtrees even if already displayed.
            labels: Text appended after a product's name on its first line, by product name.

        Returns:
            Formatted tree string.

        """
        lines: list[str] = []
        self._visited.clear()
        self._path.clear()

        # Roots first, then any product no root reaches (e.g. a disconnected cycle)
        roots = sorted(graph.get_root_products())
        others = sorted({product.name for product in graph.products} - set(roots))
        for root in roots:
            self._render_uv_node(graph, root, "", "", lines, verbose=verbose, labels=labels)
        for name in others:
            if name not in self._visited:
                self._render_uv_node(graph, name, "", "", lines, verbose=verbose, labels=labels)

        return "\n".join(lines)

    def render_file_tree_style(self, graph: DependencyGraph) -> str:
        """Render dependency tree in file tree style.

        Args:
            graph: DependencyGraph to render.

        Returns:
            Formatted tree string.

        """
        lines: list[str] = []
        self._visited.clear()

        # Find root products
        root_products = graph.get_root_products()
        if not root_products:
            root_products = graph.get_leaf_products()

        for root in sorted(root_products):
            self._render_file_node(graph, root, "", "", lines)

        return "\n".join(lines)

    def render_tree(self, graph: DependencyGraph, root: str | None = None) -> str:
        """Render dependency tree starting from a specific root.

        Args:
            graph: DependencyGraph to render.
            root: Root product name. If None, uses all root products.

        Returns:
            Formatted tree string.

        """
        lines: list[str] = []
        self._visited.clear()

        if root:
            if root not in [p.name for p in graph.products]:
                return f"Product '{root}' not found in graph"
            self._render_uv_node(graph, root, "", "", lines, verbose=False)
        else:
            root_products = graph.get_root_products()
            if not root_products:
                root_products = graph.get_leaf_products()

            for root_product in sorted(root_products):
                self._render_uv_node(graph, root_product, "", "", lines, verbose=False)

        return "\n".join(lines)

    def render_dependency_levels(self, graph: DependencyGraph) -> str:
        """Render products organized by dependency levels.

        Args:
            graph: DependencyGraph to render.

        Returns:
            Formatted levels string.

        """
        levels = graph.get_dependency_levels()
        lines: list[str] = []

        for i, level in enumerate(levels):
            lines.append(f"Level {i}: {', '.join(sorted(level))}")

        return "\n".join(lines)

    def render_topological_order(self, graph: DependencyGraph) -> str:
        """Render products in topological order.

        Args:
            graph: DependencyGraph to render.

        Returns:
            Formatted order string.

        """
        try:
            order = graph.get_topological_order()
            lines = ["Topological order (installation order):"]
            for i, product in enumerate(order, 1):
                lines.append(f"{i:2d}. {product}")
            return "\n".join(lines)
        except ValueError as e:
            return f"Cannot create topological order: {e}"

    def _render_uv_node(
        self,
        graph: DependencyGraph,
        product_name: str,
        prefix: str,
        connector: str,
        lines: list[str],
        *,
        verbose: bool = False,
        labels: Mapping[str, str] | None = None,
    ) -> None:
        """Render a single node in UV tree style.

        Args:
            graph: DependencyGraph to render.
            product_name: Name of the product to render.
            prefix: Prefix for the current line.
            connector: Connector character for the current line.
            lines: List to append lines to.
            verbose: Show all subtrees even if already displayed.
            labels: Text appended after a product's name on its first line, by product name.

        """
        if verbose and product_name in self._path:
            # Verbose expands shared subtrees; only a node on the current path is a cycle
            lines.append(f"{prefix}{connector}{product_name} (circular)")
            return
        if not verbose and product_name in self._visited:
            lines.append(f"{prefix}{connector}{product_name} (already shown)")
            return

        self._visited.add(product_name)
        self._path.add(product_name)
        label = labels.get(product_name) if labels else None
        lines.append(f"{prefix}{connector}{product_name}" + (f" {label}" if label else ""))

        # Children hang under this line: continue the parent's branch only while it has later siblings
        child_prefix = prefix + _CONTINUATION.get(connector, "")
        dependencies = sorted(graph.get_dependencies(product_name))
        for i, dep in enumerate(dependencies):
            is_last = i == len(dependencies) - 1
            self._render_uv_node(
                graph,
                dep,
                child_prefix,
                "└── " if is_last else "├── ",
                lines,
                verbose=verbose,
                labels=labels,
            )
        self._path.discard(product_name)

    def _render_file_node(
        self,
        graph: DependencyGraph,
        product_name: str,
        prefix: str,
        connector: str,
        lines: list[str],
    ) -> None:
        """Render a single node in file tree style.

        Args:
            graph: DependencyGraph to render.
            product_name: Name of the product to render.
            prefix: Prefix for the current line.
            connector: Connector character for the current line.
            lines: List to append lines to.

        """
        if product_name in self._visited:
            lines.append(f"{prefix}{connector}{product_name}/ (circular)")
            return

        self._visited.add(product_name)
        lines.append(f"{prefix}{connector}{product_name}/")

        # Get dependencies
        dependencies = sorted(graph.get_dependencies(product_name))
        if not dependencies:
            return

        # Render dependencies
        child_prefix = prefix + _CONTINUATION.get(connector, "")
        for i, dep in enumerate(dependencies):
            new_connector = "└── " if i == len(dependencies) - 1 else "├── "

            self._render_file_node(graph, dep, child_prefix, new_connector, lines)

    def render_circular_dependencies(self, graph: DependencyGraph) -> str:
        """Render circular dependencies if they exist.

        Args:
            graph: DependencyGraph to render.

        Returns:
            Formatted circular dependencies string.

        """
        cycles = graph.get_circular_dependencies()
        if not cycles:
            return "No circular dependencies found."

        lines = ["Circular dependencies found:"]
        for i, cycle in enumerate(cycles, 1):
            cycle_str = " → ".join(cycle)
            lines.append(f"{i}. {cycle_str}")

        return "\n".join(lines)

    def render_dependency_summary(self, graph: DependencyGraph) -> str:
        """Render a summary of the dependency graph.

        Args:
            graph: DependencyGraph to render.

        Returns:
            Formatted summary string.

        """
        lines = [
            "Dependency Graph Summary:",
            f"Total products: {len(graph)}",
            f"Root products: {len(graph.get_root_products())}",
            f"Leaf products: {len(graph.get_leaf_products())}",
            f"Circular dependencies: {'Yes' if graph.has_circular_dependency() else 'No'}",
        ]

        # Add root products
        root_products = graph.get_root_products()
        if root_products:
            lines.append(f"Root products: {', '.join(sorted(root_products))}")

        # Add leaf products
        leaf_products = graph.get_leaf_products()
        if leaf_products:
            lines.append(f"Leaf products: {', '.join(sorted(leaf_products))}")

        return "\n".join(lines)

    def render_product_info(self, graph: DependencyGraph, product_name: str) -> str:
        """Render detailed information about a specific product.

        Args:
            graph: DependencyGraph to render.
            product_name: Name of the product.

        Returns:
            Formatted product info string.

        """
        # Find the product
        product = None
        for p in graph.products:
            if p.name == product_name:
                product = p
                break

        if not product:
            return f"Product '{product_name}' not found."

        lines = [
            f"Product: {product.name}",
            f"Version: {product.version.to_str()}",
            f"Type: {product.type}",
            f"Categories: {', '.join(product.category_names) if product.category_names else 'None'}",
            f"Direct dependencies: {len(graph.get_dependencies(product_name))}",
            f"Direct dependents: {len(graph.get_dependents(product_name))}",
            f"Transitive dependencies: {len(graph.get_transitive_dependencies(product_name))}",
            f"Dependency depth: {graph.get_product_depth(product_name)}",
        ]

        # Add dependencies
        deps = graph.get_dependencies(product_name)
        if deps:
            lines.append(f"Dependencies: {', '.join(sorted(deps))}")

        # Add dependents
        dependents = graph.get_dependents(product_name)
        if dependents:
            lines.append(f"Dependents: {', '.join(sorted(dependents))}")

        return "\n".join(lines)
