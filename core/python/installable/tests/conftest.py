"""Fixtures for the unit tests of the installable package."""

from collections.abc import Callable, Mapping, Sequence
from unittest.mock import NonCallableMagicMock

from pathlib import Path

import pytest
from utils.version import Version
from workarea.rule_action import RuleAction
from workarea.workarea_rule import WorkareaRule
from installable.workarea_installable import WorkareaInstallable
from pytest_mock import MockerFixture
from workarea.workarea import Workarea
from installable.dependency_graph import DependencyGraph
from installable.renderer import DependencyTreeRenderer
from utils.product.product import Product

# --- dependency_graph ---


@pytest.fixture
def make_graph() -> Callable[[Mapping[str, list[str]]], DependencyGraph]:
    """Build a DependencyGraph from a ``{product: [parents]}`` mapping.

    Replaces: nothing (Product is a pure pydantic data type).
    Kind: data.
    Behaviour: ``make_graph({"a": ["b"], "b": []})`` returns a graph of real Products named after the keys, in key order.
    Not exercised: nothing.
    Scope: function.

    Returns:
        The graph factory.

    """

    def _make(parents: Mapping[str, list[str]]) -> DependencyGraph:
        return DependencyGraph([Product(name=name, parents=deps) for name, deps in parents.items()])

    return _make


# --- renderer ---


@pytest.fixture
def renderer() -> DependencyTreeRenderer:
    """Provide a fresh DependencyTreeRenderer.

    Replaces: nothing.
    Kind: data.
    Behaviour: a new renderer with no visited node.
    Not exercised: nothing.
    Scope: function (the renderer keeps state between renders).

    Returns:
        The renderer.

    """
    return DependencyTreeRenderer()


@pytest.fixture
def make_stub_graph():  # noqa: ANN201
    """Build a stub DependencyGraph answering from plain data.

    Replaces: installable.dependency_graph.DependencyGraph (duck-typed, ``spec_set`` on the used methods).
    Kind: stub.
    Behaviour: ``make_stub_graph(products=(), roots=(), leaves=(), deps=None, dependents=None, levels=(), cycles=())``; ``get_dependencies``/``get_dependents`` read ``deps``/``dependents`` (``[]`` when absent), ``get_transitive_dependencies`` reads ``deps`` too, ``get_product_depth`` returns ``2``, ``has_circular_dependency`` is ``bool(cycles)``, ``get_topological_order`` raises ``ValueError("cycle")`` when ``cycles`` is set else returns ``list(deps)``.
    Not exercised: the real graph algorithms.
    Scope: function.

    Returns:
        The stub factory.

    """

    def _make(
        products: Sequence[Product] = (),
        roots: Sequence[str] = (),
        leaves: Sequence[str] = (),
        deps: Mapping[str, list[str]] | None = None,
        dependents: Mapping[str, list[str]] | None = None,
        levels: Sequence[list[str]] = (),
        cycles: Sequence[list[str]] = (),
    ) -> NonCallableMagicMock:
        deps = deps or {}
        dependents = dependents or {}
        graph = NonCallableMagicMock(
            spec_set=[
                "products",
                "__len__",
                "get_root_products",
                "get_leaf_products",
                "get_dependencies",
                "get_dependents",
                "get_transitive_dependencies",
                "get_product_depth",
                "get_dependency_levels",
                "get_circular_dependencies",
                "has_circular_dependency",
                "get_topological_order",
            ]
        )
        graph.products = list(products)
        graph.__len__.return_value = len(products)
        graph.get_root_products.return_value = list(roots)
        graph.get_leaf_products.return_value = list(leaves)
        graph.get_dependencies.side_effect = lambda name: list(deps.get(name, []))
        graph.get_transitive_dependencies.side_effect = lambda name: list(deps.get(name, []))
        graph.get_dependents.side_effect = lambda name: list(dependents.get(name, []))
        graph.get_product_depth.return_value = 2
        graph.get_dependency_levels.return_value = [list(level) for level in levels]
        graph.get_circular_dependencies.return_value = [list(cycle) for cycle in cycles]
        graph.has_circular_dependency.return_value = bool(cycles)
        if cycles:
            graph.get_topological_order.side_effect = ValueError("cycle")
        else:
            graph.get_topological_order.return_value = list(deps)
        return graph

    return _make


# --- workarea_installable ---

_UTILS = (
    "apply_rules",
    "cleanup_unused_tests_dir",
    "clear_workarea",
    "runtime_variables",
    "setup_drf_spectacular_static",
    "setup_drf_yasg_static",
    "setup_kbot_conf",
    "setup_products",
    "setup_products_registry",
    "setup_runtime_dirs",
)


@pytest.fixture
def make_installable(tmp_path: Path):  # noqa: ANN201
    """Build a WorkareaInstallable rooted under tmp_path.

    Replaces: nothing (Workarea is a pydantic data model).
    Kind: data.
    Behaviour: ``make_installable(products=(), update_mode=False)`` uses ``<tmp_path>/installer`` and ``<tmp_path>/work``; products are created under the installer root when ``create`` is true (default).
    Not exercised: nothing.
    Scope: function (files live under tmp_path).

    Returns:
        The installable factory.

    """

    def _make(products: tuple[str, ...] = (), *, update_mode: bool = False, create: bool = True) -> WorkareaInstallable:
        for name in products:
            if create:
                (tmp_path / "installer" / name).mkdir(parents=True, exist_ok=True)
        workarea = Workarea(
            installer_root=tmp_path / "installer",
            work_root=tmp_path / "work",
            products=[Path(name) for name in products],
        )
        return WorkareaInstallable(workarea=workarea, update_mode=update_mode)

    return _make


@pytest.fixture
def mock_utils(mocker: MockerFixture) -> dict[str, object]:
    """Patch every workarea.utils function used by WorkareaInstallable.

    Replaces: installable.workarea_installable.{apply_rules, cleanup_unused_tests_dir, clear_workarea, runtime_variables, setup_drf_spectacular_static, setup_drf_yasg_static, setup_kbot_conf, setup_products, setup_products_registry, setup_runtime_dirs}.
    Kind: mock.
    Behaviour: autospec mocks returning ``None``; ``runtime_variables`` returns ``{"VAR": "value"}``.
    Not exercised: the real layout of the workarea on disk.
    Scope: function (calls are asserted).

    Returns:
        The patched functions by name.

    """
    mocks = {name: mocker.patch(f"installable.workarea_installable.{name}", autospec=True) for name in _UTILS}
    mocks["runtime_variables"].return_value = {"VAR": "value"}
    return mocks


# --- moved from test_factory.py ---


@pytest.fixture
def mock_build(mocker: MockerFixture, tmp_path: Path):  # noqa: ANN201
    """Patch the collaborators of build_workarea.

    Replaces: installer_support.installer_service.InstallerService, installable.factory.load_default_rules, installable.factory.Workarea, installable.factory.WorkareaInstallable.
    Kind: mock.
    Behaviour: the service lists products ``dependency`` and ``top_level``; the default rules are one LINK rule.
    Not exercised: product discovery, the real Workarea validation, the installable behaviour.
    Scope: function (calls are asserted).

    Returns:
        A dict of the patched collaborators.

    """
    service = mocker.patch("installer_support.installer_service.InstallerService", autospec=True)
    service.return_value.load_product_dirs.return_value = []
    service.return_value.load_products_from_disk.return_value = [Product(name="dependency"), Product(name="top_level")]
    rule = WorkareaRule(source=Path("core"), action=RuleAction.LINK)
    return {
        "service": service,
        "rules": mocker.patch("installable.factory.load_default_rules", autospec=True, return_value=[rule]),
        "rule": rule,
        "workarea": mocker.patch("installable.factory.Workarea", autospec=True),
        "installable": mocker.patch("installable.factory.WorkareaInstallable", autospec=True),
    }


# --- moved from test_workarea_installable.py ---


@pytest.fixture
def kbot_2026(mocker: MockerFixture) -> None:
    """Make the installed kbot version 2026.01 (products registry layout).

    Replaces: installable.workarea_installable.WorkareaInstallable.kbot_version.
    Kind: stub.
    Behaviour: returns ``Version("2026.01")``.
    Not exercised: reading kbot's description.xml.
    Scope: function.
    """
    mocker.patch.object(WorkareaInstallable, "kbot_version", autospec=True, return_value=Version("2026.01"))


@pytest.fixture
def kbot_2025(mocker: MockerFixture) -> None:
    """Make the installed kbot version 2025.03 (legacy layout).

    Replaces: installable.workarea_installable.WorkareaInstallable.kbot_version.
    Kind: stub.
    Behaviour: returns ``Version("2025.03")``.
    Not exercised: reading kbot's description.xml.
    Scope: function.
    """
    mocker.patch.object(WorkareaInstallable, "kbot_version", autospec=True, return_value=Version("2025.03"))


@pytest.fixture
def ready_installable(make_installable, tmp_path: Path) -> WorkareaInstallable:
    """Provide an installable whose runtime PYTHONPATH entries exist.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``work/core/python`` and ``work/rest`` exist under tmp_path.
    Not exercised: nothing.
    Scope: function.

    Returns:
        The installable.

    """
    (tmp_path / "work" / "core" / "python").mkdir(parents=True)
    (tmp_path / "work" / "rest").mkdir(parents=True)
    return make_installable()
