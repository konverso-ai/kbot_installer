"""Tests for installable.factory module."""

from pathlib import Path

import pytest
from installable.factory import build_workarea, create_installable
from pytest_mock import MockerFixture
from utils.product.product import Product
from utils.utils_for_unit_tests import compare
from workarea.rule_action import RuleAction
from workarea.workarea_rule import WorkareaRule

# --- create_installable ---


def test_createinstallable_valid_builds_class_from_loader(mocker: MockerFixture) -> None:
    cls = mocker.patch("installable.factory.factory_class", autospec=True)

    result = create_installable("workarea", workarea="w")

    assert compare("is", result, cls.return_value.return_value)


def test_createinstallable_valid_passes_kwargs_to_class(mocker: MockerFixture) -> None:
    cls = mocker.patch("installable.factory.factory_class", autospec=True)

    create_installable("workarea", workarea="w")

    cls.return_value.assert_called_once_with(workarea="w")


def test_createinstallable_valid_looks_up_installable_package(mocker: MockerFixture) -> None:
    cls = mocker.patch("installable.factory.factory_class", autospec=True)

    create_installable("workarea")

    cls.assert_called_once_with("workarea", "installable")


# --- build_workarea ---




def test_buildworkarea_valid_reads_products_of_installer(mock_build, tmp_path: Path) -> None:
    build_workarea(tmp_path / "installer", tmp_path / "work")

    mock_build["service"].assert_called_once_with(tmp_path / "installer")


def test_buildworkarea_valid_builds_workarea_from_disk_products(mock_build, tmp_path: Path) -> None:
    build_workarea(tmp_path / "installer", tmp_path / "work")

    mock_build["workarea"].assert_called_once_with(
        installer_root=tmp_path / "installer",
        work_root=tmp_path / "work",
        products=[Path("dependency"), Path("top_level")],
        rules=[mock_build["rule"]],
    )


def test_buildworkarea_valid_loads_default_rules(mock_build, tmp_path: Path) -> None:
    build_workarea(tmp_path / "installer", tmp_path / "work")

    mock_build["rules"].assert_called_once_with()


def test_buildworkarea_valid_wraps_workarea_without_installing(mock_build, tmp_path: Path) -> None:
    build_workarea(tmp_path / "installer", tmp_path / "work")

    mock_build["installable"].assert_called_once_with(workarea=mock_build["workarea"].return_value)


def test_buildworkarea_valid_returns_installable(mock_build, tmp_path: Path) -> None:
    assert compare("is", build_workarea(tmp_path / "installer", tmp_path / "work"), mock_build["installable"].return_value)
