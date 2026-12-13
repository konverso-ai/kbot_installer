"""Tests for installable.dependency_graph module."""

import pytest
from utils.utils_for_unit_tests import compare

CHAIN = {"a": ["b"], "b": ["c"], "c": []}
DIAMOND = {"a": ["b", "c"], "b": ["d"], "c": ["d"], "d": []}
CYCLE = {"a": ["b"], "b": ["a"]}


def test_init_valid_empty_graph_has_no_product(make_graph) -> None:
    assert compare("eq", len(make_graph({})), 0)


def test_init_valid_empty_graph_has_no_dependency(make_graph) -> None:
    assert compare("eq", dict(make_graph({}).dependencies), {})


def test_init_valid_records_dependencies(make_graph) -> None:
    assert compare("eq", dict(make_graph(DIAMOND).dependencies), {"a": ["b", "c"], "b": ["d"], "c": ["d"]})


def test_init_valid_records_dependents(make_graph) -> None:
    assert compare("eq", dict(make_graph(DIAMOND).dependents), {"b": ["a"], "c": ["a"], "d": ["b", "c"]})


@pytest.mark.parametrize(
    ("graph", "name", "expected"),
    [
        pytest.param(DIAMOND, "a", ["b", "c"], id="two-parents"),
        pytest.param(DIAMOND, "d", [], id="leaf"),
        pytest.param(DIAMOND, "unknown", [], id="unknown"),
    ],
)
def test_getdependencies_valid_returns_direct_parents(make_graph, graph, name: str, expected: list[str]) -> None:
    assert compare("eq", make_graph(graph).get_dependencies(name), expected)


def test_getdependencies_valid_returns_a_copy(make_graph) -> None:
    graph = make_graph(CHAIN)

    assert compare("is_not", graph.get_dependencies("a"), graph.dependencies["a"])


@pytest.mark.parametrize(
    ("graph", "name", "expected"),
    [
        pytest.param(DIAMOND, "d", ["b", "c"], id="two-dependents"),
        pytest.param(DIAMOND, "a", [], id="none"),
    ],
)
def test_getdependents_valid_returns_direct_children(make_graph, graph, name: str, expected: list[str]) -> None:
    assert compare("eq", make_graph(graph).get_dependents(name), expected)


def test_getdependents_valid_returns_a_copy(make_graph) -> None:
    graph = make_graph(CHAIN)

    assert compare("is_not", graph.get_dependents("b"), graph.dependents["b"])


@pytest.mark.parametrize(
    ("graph", "name", "expected"),
    [
        pytest.param(CHAIN, "a", ["b", "c"], id="chain"),
        pytest.param(DIAMOND, "a", ["b", "c", "d"], id="diamond-deduplicated"),
        pytest.param(CHAIN, "c", [], id="leaf"),
        pytest.param(CYCLE, "a", ["b"], id="cycle-terminates"),
    ],
)
def test_gettransitivedependencies_valid_collects_ancestors(make_graph, graph, name: str, expected: list[str]) -> None:
    assert compare("eq", sorted(make_graph(graph).get_transitive_dependencies(name)), sorted(expected))


@pytest.mark.parametrize(
    ("graph", "name", "expected"),
    [
        pytest.param(CHAIN, "c", ["a", "b"], id="chain"),
        pytest.param(DIAMOND, "d", ["a", "b", "c"], id="diamond-deduplicated"),
        pytest.param(CHAIN, "a", [], id="root"),
    ],
)
def test_gettransitivedependents_valid_collects_descendants(make_graph, graph, name: str, expected: list[str]) -> None:
    assert compare("eq", sorted(make_graph(graph).get_transitive_dependents(name)), expected)


@pytest.mark.parametrize(
    ("graph", "expected"),
    [
        pytest.param(CHAIN, False, id="chain"),
        pytest.param(DIAMOND, False, id="diamond"),
        pytest.param(CYCLE, True, id="cycle"),
        pytest.param({}, False, id="empty"),
    ],
)
def test_hascirculardependency_valid_detects_cycles(make_graph, graph, expected: bool) -> None:
    assert compare("eq", make_graph(graph).has_circular_dependency(), expected)


@pytest.mark.parametrize(
    ("graph", "expected"),
    [
        pytest.param(CYCLE, [["a", "b", "a"]], id="cycle"),
        pytest.param(DIAMOND, [], id="diamond"),
    ],
)
def test_getcirculardependencies_valid_lists_chains(make_graph, graph, expected: list[list[str]]) -> None:
    assert compare("eq", make_graph(graph).get_circular_dependencies(), expected)


@pytest.mark.parametrize(
    ("graph", "expected"),
    [
        pytest.param(CHAIN, ["c", "b", "a"], id="chain"),
        pytest.param(DIAMOND, ["d", "b", "c", "a"], id="diamond"),
    ],
)
def test_gettopologicalorder_valid_puts_dependencies_first(make_graph, graph, expected: list[str]) -> None:
    assert compare("eq", make_graph(graph).get_topological_order(), expected)


def test_gettopologicalorder_invalid_cycle_raises_value_error(make_graph) -> None:
    with pytest.raises(ValueError):  # noqa: PT011
        make_graph(CYCLE).get_topological_order()


@pytest.mark.parametrize(
    ("graph", "expected"),
    [
        pytest.param(CHAIN, ["c"], id="chain"),
        pytest.param(DIAMOND, ["d"], id="diamond"),
        pytest.param({"x": [], "y": []}, ["x", "y"], id="independent"),
    ],
)
def test_getleafproducts_valid_lists_products_without_dependencies(make_graph, graph, expected: list[str]) -> None:
    assert compare("eq", sorted(make_graph(graph).get_leaf_products()), expected)


def test_getrootproducts_valid_ignores_products_never_queried_as_dependents(make_graph) -> None:
    assert compare("eq", make_graph(CHAIN).get_root_products(), [])


def test_getrootproducts_valid_lists_queried_products_without_dependents(make_graph) -> None:
    graph = make_graph(CHAIN)
    graph.get_dependents("a")

    assert compare("eq", graph.get_root_products(), ["a"])


@pytest.mark.parametrize(
    ("graph", "expected"),
    [
        pytest.param(DIAMOND, [["d"], ["b", "c"], ["a"]], id="diamond"),
        pytest.param(CHAIN, [["c"], ["b"], ["a"]], id="chain"),
        pytest.param(CYCLE, [], id="cycle-stops"),
        pytest.param({}, [], id="empty"),
    ],
)
def test_getdependencylevels_valid_groups_products(make_graph, graph, expected: list[list[str]]) -> None:
    assert compare("eq", make_graph(graph).get_dependency_levels(), expected)


@pytest.mark.parametrize(
    ("graph", "root", "expected"),
    [
        pytest.param(DIAMOND, "a", ["a", "b", "c", "d"], id="diamond-visits-once"),
        pytest.param(CHAIN, "c", ["c"], id="leaf"),
    ],
)
def test_getbfsorder_valid_walks_breadth_first(make_graph, graph, root: str, expected: list[str]) -> None:
    assert compare("eq", make_graph(graph).get_bfs_order(root), expected)


@pytest.mark.parametrize(
    ("root", "expected"),
    [
        pytest.param("a", ["a", "b", "c", "d"], id="known-root"),
        pytest.param("unknown", [], id="unknown-root"),
    ],
)
def test_getbfsorderedproducts_valid_returns_products_in_order(make_graph, root: str, expected: list[str]) -> None:
    graph = make_graph(DIAMOND)

    assert compare("eq", [p.name for p in graph.get_bfs_ordered_products(root)], expected)


@pytest.mark.parametrize(
    ("graph", "name", "expected"),
    [
        pytest.param(CHAIN, "a", 2, id="chain"),
        pytest.param(DIAMOND, "a", 2, id="diamond"),
        pytest.param(CHAIN, "c", 0, id="leaf"),
        pytest.param(CYCLE, "a", 2, id="cycle-stops"),
    ],
)
def test_getproductdepth_valid_returns_longest_chain(make_graph, graph, name: str, expected: int) -> None:
    assert compare("eq", make_graph(graph).get_product_depth(name), expected)


@pytest.mark.parametrize(("depth", "expected"), [(0, ["c"]), (1, ["b"]), (2, ["a"]), (3, [])])
def test_getproductsatdepth_valid_lists_products(make_graph, depth: int, expected: list[str]) -> None:
    assert compare("eq", make_graph(CHAIN).get_products_at_depth(depth), expected)


def test_iter_valid_yields_products_in_order(make_graph) -> None:
    assert compare("eq", [p.name for p in make_graph(CHAIN)], ["a", "b", "c"])


def test_len_valid_counts_products(make_graph) -> None:
    assert compare("eq", len(make_graph(CHAIN)), 3)


def test_str_valid_summarizes_counts(make_graph) -> None:
    assert compare("eq", str(make_graph(CHAIN)), "DependencyGraph(products=3, dependencies=2)")


def test_repr_valid_lists_product_names(make_graph) -> None:
    assert compare("eq", repr(make_graph(CHAIN)), "DependencyGraph(products=['a', 'b', 'c'])")
