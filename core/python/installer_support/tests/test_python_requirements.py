"""Tests for installer_support.python_requirements."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from installer_support.python_requirements import install_product_python_requirements


def test_installproductpythonrequirements_valid_skips_when_pip3_is_missing(
    tmp_path: Path, mock_python_requirements_run: Any, stub_installer_service: Any
) -> None:
    install_product_python_requirements(tmp_path)

    mock_python_requirements_run.assert_not_called()


def test_installproductpythonrequirements_valid_reads_products_from_the_installer_dir(
    tmp_path: Path, make_pip3: Callable[[Path], Path], stub_installer_service: Any
) -> None:
    make_pip3(tmp_path)

    install_product_python_requirements(tmp_path)

    stub_installer_service.assert_called_once_with(tmp_path)


@pytest.mark.parametrize("type_", ["framework", "solution", "customer"])
def test_installproductpythonrequirements_valid_installs_requirements_with_pip3(
    tmp_path: Path,
    make_pip3: Callable[[Path], Path],
    make_product_dir: Callable[..., Path],
    make_stub_product: Callable[..., Any],
    stub_installer_service: Any,
    stub_site_packages: Any,
    mock_python_requirements_run: Any,
    type_: str,
) -> None:
    pip3 = make_pip3(tmp_path)
    make_product_dir(tmp_path, "prod", type_=type_, with_requirements=True)
    stub_installer_service.return_value.load_products_from_disk.return_value = [make_stub_product("prod", type_)]

    install_product_python_requirements(tmp_path)

    mock_python_requirements_run.assert_called_once_with(
        [str(pip3), "install", "-r", str(tmp_path / "prod" / "requirements.txt"), "--quiet", "--disable-pip-version-check"],
        check=False,
    )


@pytest.mark.parametrize(
    "type_, with_requirements",
    [
        pytest.param("site", True, id="other-type"),
        pytest.param("solution", False, id="no-requirements-file"),
    ],
)
def test_installproductpythonrequirements_valid_skips_products_without_requirements_to_install(
    tmp_path: Path,
    make_pip3: Callable[[Path], Path],
    make_product_dir: Callable[..., Path],
    make_stub_product: Callable[..., Any],
    stub_installer_service: Any,
    stub_site_packages: Any,
    mock_python_requirements_run: Any,
    type_: str,
    with_requirements: bool,
) -> None:
    make_pip3(tmp_path)
    make_product_dir(tmp_path, "prod", type_=type_, with_requirements=with_requirements)
    stub_installer_service.return_value.load_products_from_disk.return_value = [make_stub_product("prod", type_)]

    install_product_python_requirements(tmp_path)

    mock_python_requirements_run.assert_not_called()


def test_installproductpythonrequirements_valid_does_not_resolve_python_without_requirements(
    tmp_path: Path, make_pip3: Callable[[Path], Path], stub_installer_service: Any, stub_site_packages: Any
) -> None:
    make_pip3(tmp_path)

    install_product_python_requirements(tmp_path)

    stub_site_packages.assert_not_called()


@pytest.mark.parametrize("site_packages", [None, Path("/nonexistent/site-packages")], ids=["unresolved", "not-a-dir"])
def test_installproductpythonrequirements_invalid_raises_when_thirdparty_python_is_missing(
    tmp_path: Path,
    make_pip3: Callable[[Path], Path],
    make_product_dir: Callable[..., Path],
    make_stub_product: Callable[..., Any],
    stub_installer_service: Any,
    stub_site_packages: Any,
    site_packages: Path | None,
) -> None:
    make_pip3(tmp_path)
    make_product_dir(tmp_path, "prod", with_requirements=True)
    stub_installer_service.return_value.load_products_from_disk.return_value = [make_stub_product("prod")]
    stub_site_packages.return_value = site_packages

    with pytest.raises(RuntimeError, match="3rdparty Python is missing"):
        install_product_python_requirements(tmp_path)


def test_installproductpythonrequirements_invalid_raises_when_pip_fails(
    tmp_path: Path,
    make_pip3: Callable[[Path], Path],
    make_product_dir: Callable[..., Path],
    make_stub_product: Callable[..., Any],
    make_completed_process: Callable[..., Any],
    stub_installer_service: Any,
    stub_site_packages: Any,
    mock_python_requirements_run: Any,
) -> None:
    make_pip3(tmp_path)
    make_product_dir(tmp_path, "my-solution", with_requirements=True)
    stub_installer_service.return_value.load_products_from_disk.return_value = [make_stub_product("my-solution")]
    mock_python_requirements_run.return_value = make_completed_process(3)

    with pytest.raises(RuntimeError, match=r"my-solution.*exit 3"):
        install_product_python_requirements(tmp_path)
