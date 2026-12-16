"""Tests for installable.renderer module."""

import pytest
from installable.renderer import DependencyTreeRenderer
from utils.product.product import Product
from utils.utils_for_unit_tests import compare


def _products(*names: str) -> list[Product]:
    return [Product(name=name) for name in names]


SHARED = {"r": ["x", "y"], "x": ["y"]}
SHARED_UV = "r\n├── x\n│   └── y\n└── y"

# --- render_uv_tree_style ---


@pytest.mark.parametrize(
    ("kwargs", "verbose", "expected"),
    [
        pytest.param({"roots": ["r"], "deps": {"r": ["y", "x"]}}, False, "r\n├── x\n└── y", id="sorted-dependencies"),
        pytest.param({"products": _products("b", "a")}, False, "a\nb", id="no-root-uses-all-products"),
        pytest.param({"roots": ["r"], "deps": SHARED}, False, SHARED_UV + " (already shown)", id="already-shown"),
        pytest.param({"roots": ["r"], "deps": SHARED}, True, SHARED_UV, id="verbose-expands-shared-subtree"),
        pytest.param({"roots": ["r"], "deps": {"r": ["x"], "x": ["r"]}}, True, "r\n└── x\n    └── r (circular)", id="verbose-circular"),
        pytest.param({"products": _products("a", "b", "s"), "roots": ["s"], "deps": {"a": ["b"], "b": ["a"]}}, False, "s\na\n└── b\n    └── a (already shown)", id="disconnected-cycle-kept"),
        pytest.param({"roots": ["r1", "r2"], "deps": {"r1": ["x"], "r2": ["x"]}}, False, "r1\n└── x\nr2\n└── x (already shown)", id="visited-kept-across-roots"),
        pytest.param({"roots": ["r1", "r2"], "deps": {"r1": ["x"], "r2": ["x"]}}, True, "r1\n└── x\nr2\n└── x", id="verbose-resets-per-root"),
        pytest.param({"roots": ["z", "a"]}, False, "a\nz", id="roots-sorted"),
    ],
)
def test_renderuvtreestyle_valid_draws_tree(kwargs: dict, verbose: bool, expected: str, renderer, make_stub_graph) -> None:
    assert compare("eq", renderer.render_uv_tree_style(make_stub_graph(**kwargs), verbose=verbose), expected)


def test_renderuvtreestyle_valid_forgets_previous_render(renderer, make_stub_graph) -> None:
    graph = make_stub_graph(roots=["r"])
    renderer.render_uv_tree_style(graph)

    assert compare("eq", renderer.render_uv_tree_style(graph), "r")


def test_renderuvtreestyle_valid_appends_labels_after_names(renderer, make_stub_graph) -> None:
    graph = make_stub_graph(roots=["r"], deps={"r": ["x"]})

    assert compare("eq", renderer.render_uv_tree_style(graph, labels={"r": "1 [a]", "x": "2 [b]"}), "r 1 [a]\n└── x 2 [b]")


# --- render_file_tree_style ---


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        pytest.param({"roots": ["r"], "deps": {"r": ["b", "a"]}}, "r/\n├── a/\n└── b/", id="roots"),
        pytest.param({"leaves": ["l"]}, "l/", id="no-root-uses-leaves"),
        pytest.param({"roots": ["r"], "deps": SHARED}, "r/\n├── x/\n│   └── y/\n└── y/ (circular)", id="circular"),
    ],
)
def test_renderfiletreestyle_valid_draws_tree(kwargs: dict, expected: str, renderer, make_stub_graph) -> None:
    assert compare("eq", renderer.render_file_tree_style(make_stub_graph(**kwargs)), expected)


# --- render_tree ---


@pytest.mark.parametrize(
    ("kwargs", "root", "expected"),
    [
        pytest.param({"products": _products("a")}, "z", "Product 'z' not found in graph", id="unknown-root"),
        pytest.param({"products": _products("r", "x"), "deps": {"r": ["x"]}}, "r", "r\n└── x", id="given-root"),
        pytest.param({"roots": ["b", "a"]}, None, "a\nb", id="graph-roots"),
        pytest.param({"leaves": ["l"]}, None, "l", id="no-root-uses-leaves"),
    ],
)
def test_rendertree_valid_draws_tree(kwargs: dict, root: str | None, expected: str, renderer, make_stub_graph) -> None:
    assert compare("eq", renderer.render_tree(make_stub_graph(**kwargs), root), expected)


# --- render_dependency_levels ---


@pytest.mark.parametrize(
    ("levels", "expected"),
    [
        pytest.param([["b", "a"], ["c"]], "Level 0: a, b\nLevel 1: c", id="levels"),
        pytest.param([], "", id="empty"),
    ],
)
def test_renderdependencylevels_valid_lists_levels(levels: list, expected: str, renderer, make_stub_graph) -> None:
    assert compare("eq", renderer.render_dependency_levels(make_stub_graph(levels=levels)), expected)


# --- render_topological_order ---


def test_rendertopologicalorder_valid_numbers_products(renderer, make_stub_graph) -> None:
    graph = make_stub_graph(deps={"c": [], "b": []})

    assert compare("eq", renderer.render_topological_order(graph), "Topological order (installation order):\n 1. c\n 2. b")


def test_rendertopologicalorder_invalid_cycle_is_reported(renderer, make_stub_graph) -> None:
    graph = make_stub_graph(cycles=[["a", "a"]])

    assert compare("eq", renderer.render_topological_order(graph), "Cannot create topological order: cycle")


# --- render_circular_dependencies ---


@pytest.mark.parametrize(
    ("cycles", "expected"),
    [
        pytest.param([], "No circular dependencies found.", id="none"),
        pytest.param([["a", "b", "a"], ["c", "c"]], "Circular dependencies found:\n1. a → b → a\n2. c → c", id="two-cycles"),
    ],
)
def test_rendercirculardependencies_valid_lists_cycles(cycles: list, expected: str, renderer, make_stub_graph) -> None:
    assert compare("eq", renderer.render_circular_dependencies(make_stub_graph(cycles=cycles)), expected)


# --- render_dependency_summary ---


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        pytest.param(
            {"products": _products("a", "b"), "roots": ["b", "a"], "leaves": ["z", "y"]},
            "Dependency Graph Summary:\nTotal products: 2\nRoot products: 2\nLeaf products: 2\n"
            "Circular dependencies: No\nRoot products: a, b\nLeaf products: y, z",
            id="roots-and-leaves",
        ),
        pytest.param(
            {"cycles": [["a", "a"]]},
            "Dependency Graph Summary:\nTotal products: 0\nRoot products: 0\nLeaf products: 0\nCircular dependencies: Yes",
            id="empty-with-cycle",
        ),
    ],
)
def test_renderdependencysummary_valid_summarizes_graph(kwargs: dict, expected: str, renderer, make_stub_graph) -> None:
    assert compare("eq", renderer.render_dependency_summary(make_stub_graph(**kwargs)), expected)


# --- render_product_info ---


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        pytest.param(
            {"products": _products("a")},
            "Product: a\nVersion: \nType: solution\nCategories: None\nDirect dependencies: 0\n"
            "Direct dependents: 0\nTransitive dependencies: 0\nDependency depth: 2",
            id="isolated",
        ),
        pytest.param(
            {"products": _products("a"), "deps": {"a": ["c", "b"]}, "dependents": {"a": ["d"]}},
            "Product: a\nVersion: \nType: solution\nCategories: None\nDirect dependencies: 2\n"
            "Direct dependents: 1\nTransitive dependencies: 2\nDependency depth: 2\nDependencies: b, c\nDependents: d",
            id="with-links",
        ),
    ],
)
def test_renderproductinfo_valid_describes_product(kwargs: dict, expected: str, renderer, make_stub_graph) -> None:
    assert compare("eq", renderer.render_product_info(make_stub_graph(**kwargs), "a"), expected)


def test_renderproductinfo_valid_lists_categories(renderer, make_stub_graph) -> None:
    graph = make_stub_graph(products=[Product(name="a", categories=["x", "y"])])

    assert compare("in", "Categories: x, y", renderer.render_product_info(graph, "a"))


def test_renderproductinfo_valid_unknown_product_is_reported(renderer, make_stub_graph) -> None:
    assert compare("eq", renderer.render_product_info(make_stub_graph(products=_products("a")), "z"), "Product 'z' not found.")
