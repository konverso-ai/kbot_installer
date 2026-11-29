"""Tests for installer_support.installer_service."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from pytest_mock import MockerFixture

from installer_support.installer_service import InstallerService
from utils.utils_for_unit_tests import compare


@pytest.fixture
def make_installer_dir(tmp_path: Path) -> Callable[..., Path]:
    """Return a factory creating an installer directory holding product folders.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``make_installer_dir(*names, with_json=(), without_xml=())`` creates a folder per name with a
        ``description.xml`` (and a ``description.json`` for the names in ``with_json``); names in
        ``without_xml`` get no description; a plain file ``readme`` is always added.
    Not exercised: the content of the description files.
    Scope: function.
    """

    def _make(*names: str, with_json: tuple[str, ...] = (), without_xml: tuple[str, ...] = ()) -> Path:
        for name in names:
            folder = tmp_path / name
            folder.mkdir()
            if name not in without_xml:
                (folder / "description.xml").write_text("<product/>", encoding="utf-8")
            if name in with_json:
                (folder / "description.json").write_text("{}", encoding="utf-8")
        (tmp_path / "readme").write_text("not a product", encoding="utf-8")
        return tmp_path

    return _make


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
