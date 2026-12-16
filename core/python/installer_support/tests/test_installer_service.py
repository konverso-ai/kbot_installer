"""Tests for installer_support.installer_service."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import create_autospec

import pytest
from pytest_mock import MockerFixture

from git.versioner.base import VersionerBase
from installer_support.installer_service import InstallerService, _version_label
from utils.bundle import Bundle
from utils.product.build import Build
from utils.product.product import Product
from utils.utils_for_unit_tests import compare


def test_installerservice_valid_stores_installer_dir_as_path(mock_installation_table_cls: Any) -> None:
    assert compare("eq", InstallerService("/some/dir").installer_dir, Path("/some/dir"))


@pytest.mark.parametrize("verbose", [True, False])
def test_installerservice_valid_stores_verbose_flag(mock_installation_table_cls: Any, verbose: bool) -> None:
    assert compare("eq", InstallerService("/d", verbose=verbose).verbose, verbose)


def test_installerservice_valid_builds_table_with_verbose_flag(mock_installation_table_cls: Any) -> None:
    InstallerService("/d", verbose=True)

    mock_installation_table_cls.assert_called_once_with(verbose=True)


def test_getinstallationtable_valid_returns_the_service_table(mock_installation_table_cls: Any) -> None:
    service = InstallerService("/d")

    assert compare("is", service.get_installation_table(), mock_installation_table_cls.return_value)


def test_listproducts_valid_reports_no_product(mocker: MockerFixture, mock_installation_table_cls: Any) -> None:
    mocker.patch.object(InstallerService, "load_products_from_disk", autospec=True, return_value=[])

    assert compare("eq", InstallerService("/d").list_products(), "No products installed.")


@pytest.mark.parametrize(
    "products, expected",
    [
        pytest.param(
            [("child", "solution", ())],
            "Installed products:\n==================\n- child (solution)",
            id="no-dependencies",
        ),
        pytest.param(
            [("child", "solution", ()), ("parent", "framework", ("child", "other"))],
            "Installed products:\n==================\n- child (solution)\n- parent (framework)\n"
            "  Dependencies: child, other",
            id="with-dependencies",
        ),
    ],
)
def test_listproducts_valid_lists_products_flat(
    mocker: MockerFixture,
    mock_installation_table_cls: Any,
    make_stub_product: Callable[..., Any],
    products: list[tuple[str, str, tuple[str, ...]]],
    expected: str,
) -> None:
    stubs = [make_stub_product(name, type_, parents) for name, type_, parents in products]
    mocker.patch.object(InstallerService, "load_products_from_disk", autospec=True, return_value=stubs)

    assert compare("eq", InstallerService("/d").list_products(), expected)


def test_listproducts_valid_renders_tree_from_the_dependency_graph(
    mocker: MockerFixture,
    mock_installation_table_cls: Any,
    mock_dependency_graph_cls: Any,
    mock_renderer_cls: Any,
    make_stub_product: Callable[..., Any],
) -> None:
    products = [make_stub_product("a")]
    mocker.patch.object(InstallerService, "load_products_from_disk", autospec=True, return_value=products)

    assert compare("eq", InstallerService("/d").list_products(as_tree=True), "<tree>")


def test_listproducts_valid_builds_graph_from_products_when_tree(
    mocker: MockerFixture,
    mock_installation_table_cls: Any,
    mock_dependency_graph_cls: Any,
    mock_renderer_cls: Any,
    make_stub_product: Callable[..., Any],
) -> None:
    products = [make_stub_product("a")]
    mocker.patch.object(InstallerService, "load_products_from_disk", autospec=True, return_value=products)

    InstallerService("/d").list_products(as_tree=True)

    mock_dependency_graph_cls.assert_called_once_with(products)


@pytest.mark.parametrize("verbose", [True, False])
def test_listproducts_valid_forwards_verbose_to_the_renderer(
    mocker: MockerFixture,
    mock_installation_table_cls: Any,
    mock_dependency_graph_cls: Any,
    mock_renderer_cls: Any,
    make_stub_product: Callable[..., Any],
    verbose: bool,
) -> None:
    mocker.patch.object(
        InstallerService, "load_products_from_disk", autospec=True, return_value=[make_stub_product("a")]
    )

    InstallerService("/d").list_products(as_tree=True, verbose=verbose)

    mock_renderer_cls.return_value.render_uv_tree_style.assert_called_once_with(
        mock_dependency_graph_cls.return_value, verbose=verbose
    )


def test_loadproductsfromdisk_valid_returns_the_products_of_each_folder(
    mocker: MockerFixture, mock_installation_table_cls: Any, make_stub_product: Callable[..., Any]
) -> None:
    first, second = make_stub_product("a"), make_stub_product("b")
    mocker.patch.object(
        InstallerService,
        "load_product_dirs",
        autospec=True,
        return_value=[(Path("/d/a"), first), (Path("/d/b"), second)],
    )

    assert compare("eq", InstallerService("/d").load_products_from_disk(), [first, second])


def test_loadproductdirs_valid_returns_nothing_for_a_missing_directory(
    tmp_path: Path, mock_installation_table_cls: Any, mock_product_cls: Any
) -> None:
    assert compare("eq", InstallerService(tmp_path / "absent").load_product_dirs(), [])


def test_loadproductdirs_valid_ignores_folders_without_description_and_plain_files(
    make_installer_dir: Callable[..., Path], mock_installation_table_cls: Any, mock_product_cls: Any
) -> None:
    installer_dir = make_installer_dir("empty", without_xml=("empty",))

    assert compare("eq", InstallerService(installer_dir).load_product_dirs(), [])


def test_loadproductdirs_valid_returns_folder_product_pairs_sorted_by_folder(
    make_installer_dir: Callable[..., Path],
    mock_installation_table_cls: Any,
    mock_product_cls: Any,
    make_stub_product: Callable[..., Any],
) -> None:
    installer_dir = make_installer_dir("b", "a")
    product_a, product_b = make_stub_product("a"), make_stub_product("b")
    mock_product_cls.from_xml_file.side_effect = [product_a, product_b]

    expected = [(installer_dir / "a", product_a), (installer_dir / "b", product_b)]
    assert compare("eq", InstallerService(installer_dir).load_product_dirs(), expected)


def test_loadproductdirs_valid_merges_the_description_json(
    make_installer_dir: Callable[..., Path],
    mock_installation_table_cls: Any,
    mock_product_cls: Any,
    make_stub_product: Callable[..., Any],
) -> None:
    installer_dir = make_installer_dir("a", with_json=("a",))
    merged = make_stub_product("merged")
    mock_product_cls.merge.return_value = merged

    assert compare("eq", InstallerService(installer_dir).load_product_dirs(), [(installer_dir / "a", merged)])


def test_loadproductdirs_valid_reads_the_json_next_to_the_xml(
    make_installer_dir: Callable[..., Path], mock_installation_table_cls: Any, mock_product_cls: Any
) -> None:
    installer_dir = make_installer_dir("a", with_json=("a",))

    InstallerService(installer_dir).load_product_dirs()

    mock_product_cls.from_json_file.assert_called_once_with(installer_dir / "a" / "description.json")


@pytest.mark.parametrize("error", [ValueError("bad xml"), OSError("unreadable")])
def test_loadproductdirs_valid_skips_folders_that_fail_to_load(
    make_installer_dir: Callable[..., Path], mock_installation_table_cls: Any, mock_product_cls: Any, error: Exception
) -> None:
    installer_dir = make_installer_dir("a")
    mock_product_cls.from_xml_file.side_effect = error

    assert compare("eq", InstallerService(installer_dir).load_product_dirs(), [])


def _write_product(installer_dir: Path, name: str, *, version: str = "", parents: tuple[str, ...] = ()) -> Path:
    product_dir = installer_dir / name
    product_dir.mkdir(parents=True)
    parent_nodes = "".join(f'<parent name="{parent}"/>' for parent in parents)
    (product_dir / "description.xml").write_text(
        f'<product name="{name}" version="{version}" type="solution"><parents>{parent_nodes}</parents></product>',
        encoding="utf-8",
    )
    return product_dir


def test_installedbundle_valid_none_without_bundle_json(tmp_path: Path) -> None:
    assert compare("is", InstallerService(tmp_path).installed_bundle(), None)


def test_installedbundle_valid_reads_bundle_json(tmp_path: Path) -> None:
    bundle = Bundle(name="ev-basic", version="2025.03.0016", versions=[])
    (tmp_path / "bundle.json").write_text(json.dumps(bundle.to_json()), encoding="utf-8")

    installed = InstallerService(tmp_path).installed_bundle()

    assert compare("eq", installed and (installed.name, installed.version.to_json_str()), ("ev-basic", "2025.03.0016"))


def test_renderversiontree_valid_reports_no_product(tmp_path: Path) -> None:
    assert compare("eq", InstallerService(tmp_path).render_version_tree(), "No products installed.")


def test_renderversiontree_valid_labels_storage_download_and_local_build(tmp_path: Path) -> None:
    kbot = _write_product(tmp_path, "kbot", version="2025.03")
    build = Build(branch="release-2025.03-dev", commit="b7c1d2e3f4a5b6c7d8e9")
    (kbot / "description.json").write_text(json.dumps(Product(name="kbot", build=build).to_json()), encoding="utf-8")
    _write_product(tmp_path, "ithd", version="2025.03", parents=("kbot",))

    assert compare(
        "eq",
        InstallerService(tmp_path).render_version_tree(),
        "ithd 2025.03 [local build]\n└── kbot 2025.03 @ b7c1d2e3f4 [storage release-2025.03-dev]",
    )


def test_versionlabel_invalid_unexpected_versioner_error_still_lists_product(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    versioner = create_autospec(VersionerBase, instance=True)
    versioner.describe_head.side_effect = NotImplementedError("reftable")
    product = Product(name="p", version="1.2.3")

    assert compare("eq", _version_label(tmp_path, product, versioner), "1.2.3 [local git working copy]")
