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
