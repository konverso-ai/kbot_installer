"""Tests for utils.deps module."""

import json
import runpy
import sys
from pathlib import Path

import pytest
from utils import deps
from utils.deps import (
    build_dependency_file,
    build_dependency_file_rec,
    build_work_area_dependency_file,
    get_dependency,
)
from utils.utils_for_unit_tests import compare


def _entry(name: str, parents: list[str], installer: Path) -> dict:
    path = installer / name
    return {
        "name": name,
        "parents": parents,
        "path": str(path),
        "description": str(path / "description.xml"),
    }


def test_builddependencyfilerec_valid_returns_product_definition(fake_product_catalog, tmp_path: Path) -> None:
    fake_product_catalog({"A": []})

    result = build_dependency_file_rec("A", str(tmp_path), [])

    assert compare("eq", result, _entry("A", [], tmp_path))


def test_builddependencyfilerec_valid_reads_description_xml(fake_product_catalog, tmp_path: Path) -> None:
    mock_product = fake_product_catalog({"A": []})

    build_dependency_file_rec("A", str(tmp_path), [])

    mock_product.from_xml_file.assert_called_once_with(str(tmp_path / "A" / "description.xml"))


@pytest.mark.parametrize(
    ("catalog", "expected_names"),
    [
        pytest.param({"A": []}, ["A"], id="no-parent"),
        pytest.param({"A": ["B"], "B": []}, ["B", "A"], id="parent-first"),
        pytest.param({"A": ["B"], "B": ["C"], "C": []}, ["C", "B", "A"], id="chain"),
        pytest.param({"A": ["B", "C"], "B": ["C"], "C": []}, ["C", "B", "A"], id="shared-parent-once"),
    ],
)
def test_builddependencyfilerec_valid_appends_parents_before_children(
    fake_product_catalog, tmp_path: Path, catalog, expected_names
) -> None:
    fake_product_catalog(catalog)
    products: list[dict] = []

    build_dependency_file_rec("A", str(tmp_path), products)

    assert compare("eq", [p["name"] for p in products], expected_names)


@pytest.mark.parametrize(
    ("visit_status", "expected"),
    [
        pytest.param({"A": "open"}, False, id="open"),
        pytest.param({"A": "closed"}, True, id="closed"),
        pytest.param({"B": "open"}, False, id="open-parent"),
    ],
)
def test_builddependencyfilerec_valid_honours_visit_status(
    fake_product_catalog, tmp_path: Path, visit_status, expected
) -> None:
    fake_product_catalog({"A": ["B"], "B": []})

    assert compare("eq", build_dependency_file_rec("A", str(tmp_path), [], visit_status), expected)


def test_builddependencyfilerec_valid_skips_product_on_open_parent(fake_product_catalog, tmp_path: Path) -> None:
    fake_product_catalog({"A": ["B"], "B": []})
    products: list[dict] = []

    build_dependency_file_rec("A", str(tmp_path), products, {"B": "open"})

    assert compare("eq", products, [])


def test_builddependencyfile_valid_writes_reversed_products(fake_product_catalog, tmp_path: Path) -> None:
    fake_product_catalog({"A": ["B"], "B": []})
    target = tmp_path / "products.json"

    build_dependency_file("A", str(tmp_path), str(target))

    assert compare(
        "eq",
        json.loads(target.read_text(encoding="utf-8")),
        [_entry("A", ["B"], tmp_path), _entry("B", [], tmp_path)],
    )


def test_builddependencyfile_valid_returns_none(fake_product_catalog, tmp_path: Path) -> None:
    fake_product_catalog({"A": []})

    assert compare("is", build_dependency_file("A", str(tmp_path), str(tmp_path / "p.json")), None)


def test_getdependency_valid_returns_reversed_products(fake_product_catalog, tmp_path: Path) -> None:
    fake_product_catalog({"A": ["B"], "B": []})

    assert compare(
        "eq",
        get_dependency("A", str(tmp_path), str(tmp_path / "work")),
        [_entry("A", ["B"], tmp_path), _entry("B", [], tmp_path)],
    )


@pytest.mark.parametrize("make_var", [True, False], ids=["var-exists", "var-missing"])
def test_buildworkareadependencyfile_valid_writes_products_file(
    fake_product_catalog, tmp_path: Path, make_var
) -> None:
    fake_product_catalog({"A": []})
    work = tmp_path / "work"
    (work / "var" if make_var else work).mkdir(parents=True)

    build_work_area_dependency_file("A", str(tmp_path), str(work))

    assert compare(
        "eq",
        json.loads((work / "var" / "products.json").read_text(encoding="utf-8")),
        [_entry("A", [], tmp_path)],
    )


def test_buildworkareadependencyfile_valid_returns_none(fake_product_catalog, tmp_path: Path) -> None:
    fake_product_catalog({"A": []})
    (tmp_path / "work").mkdir()

    assert compare("is", build_work_area_dependency_file("A", str(tmp_path), str(tmp_path / "work")), None)


def test_main_valid_builds_work_area_dependency_file(mocker, fake_product_catalog, monkeypatch, tmp_path: Path) -> None:
    catalog_product = fake_product_catalog({"A": []})
    # The re-executed script imports Product from utils.product.product, not from utils.deps.
    mocker.patch(
        "utils.product.product.Product.from_xml_file",
        autospec=True,
        side_effect=catalog_product.from_xml_file.side_effect,
    )
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.setattr(sys, "argv", ["deps", "-p", "A", "-i", str(tmp_path), "-w", str(work)])

    runpy.run_path(deps.__file__, run_name="__main__")

    assert compare("is", (work / "var" / "products.json").is_file(), True)
