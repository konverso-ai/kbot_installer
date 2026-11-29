"""Tests for installable.workarea_installable module."""

import contextlib
import os
from pathlib import Path

import pytest
from installable.workarea_installable import KBOT_2026_01, WorkareaInstallable
from pytest_mock import MockerFixture
from utils.utils_for_unit_tests import compare
from utils.version import Version
from workarea.workarea import Workarea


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


# --- install: common ---


def test_install_valid_creates_work_root(make_installable, mock_utils, kbot_2026, tmp_path: Path) -> None:
    make_installable().install()

    assert compare("eq", (tmp_path / "work").is_dir(), True)


def test_install_valid_reads_runtime_variables_of_work_root(make_installable, mock_utils, kbot_2026, tmp_path: Path) -> None:
    make_installable().install()

    mock_utils["runtime_variables"].assert_called_once_with(tmp_path / "work")


def test_install_valid_applies_rules_to_existing_product(make_installable, mock_utils, kbot_2026, tmp_path: Path) -> None:
    installable = make_installable(("productA",))

    installable.install()

    mock_utils["apply_rules"].assert_called_once_with(
        product_root=tmp_path / "installer" / "productA",
        work_root=tmp_path / "work",
        rules=installable.workarea.rules,
        runtime_variables={"VAR": "value"},
        claimed=set(),
        interactive=False,
    )


def test_install_valid_skips_missing_product(make_installable, mock_utils, kbot_2026) -> None:
    make_installable(("missing",), create=False).install()

    mock_utils["apply_rules"].assert_not_called()


def test_install_valid_forwards_update_mode_to_rules(make_installable, mock_utils, kbot_2026) -> None:
    make_installable(("productA",), update_mode=True).install()

    assert compare("is", mock_utils["apply_rules"].call_args.kwargs["interactive"], True)


def test_install_valid_sets_up_runtime_dirs(make_installable, mock_utils, kbot_2026, tmp_path: Path) -> None:
    make_installable().install()

    mock_utils["setup_runtime_dirs"].assert_called_once_with(tmp_path / "work")


@pytest.mark.parametrize("update_mode", [False, True])
def test_install_valid_cleans_tests_dir_with_resolved_product_roots(
    update_mode: bool, make_installable, mock_utils, kbot_2026, tmp_path: Path
) -> None:
    make_installable(("productA",), update_mode=update_mode).install()

    mock_utils["cleanup_unused_tests_dir"].assert_called_once_with(
        tmp_path / "work", [tmp_path / "installer" / "productA"], interactive=update_mode
    )


# --- install: kbot >= 2026.01 ---


def test_install_valid_2026_registers_products_in_registry(make_installable, mock_utils, kbot_2026, tmp_path: Path) -> None:
    make_installable(("productA",)).install()

    mock_utils["setup_products_registry"].assert_called_once_with(
        tmp_path / "work", [tmp_path / "installer" / "productA"]
    )


@pytest.mark.parametrize("skipped", ["setup_products", "setup_kbot_conf", "setup_drf_yasg_static"])
def test_install_valid_2026_skips_legacy_setup(skipped: str, make_installable, mock_utils, kbot_2026) -> None:
    make_installable().install()

    mock_utils[skipped].assert_not_called()


def test_install_valid_2026_serves_drf_spectacular_static(make_installable, mock_utils, kbot_2026, tmp_path: Path) -> None:
    make_installable().install()

    mock_utils["setup_drf_spectacular_static"].assert_called_once_with(tmp_path / "work", tmp_path / "installer")


# --- install: kbot < 2026.01 ---


def test_install_valid_legacy_links_products(make_installable, mock_utils, kbot_2025, tmp_path: Path) -> None:
    make_installable(("productA",)).install()

    mock_utils["setup_products"].assert_called_once_with(tmp_path / "work", [tmp_path / "installer" / "productA"])


@pytest.mark.parametrize("skipped", ["setup_products_registry", "setup_drf_spectacular_static"])
def test_install_valid_legacy_skips_2026_setup(skipped: str, make_installable, mock_utils, kbot_2025) -> None:
    make_installable().install()

    mock_utils[skipped].assert_not_called()


def test_install_valid_legacy_writes_default_conf(make_installable, mock_utils, kbot_2025, tmp_path: Path) -> None:
    make_installable().install()

    mock_utils["setup_kbot_conf"].assert_called_once_with(tmp_path / "work")


def test_install_valid_legacy_serves_drf_yasg_static(make_installable, mock_utils, kbot_2025, tmp_path: Path) -> None:
    make_installable().install()

    mock_utils["setup_drf_yasg_static"].assert_called_once_with(tmp_path / "work", tmp_path / "installer")


@pytest.mark.parametrize("version", ["2026.01", "2026.01.3", "2027.01"])
def test_install_valid_threshold_versions_use_registry(version: str, make_installable, mock_utils, mocker: MockerFixture) -> None:
    mocker.patch.object(WorkareaInstallable, "kbot_version", autospec=True, return_value=Version(version))

    make_installable().install()

    mock_utils["setup_products_registry"].assert_called_once()


def test_install_invalid_layout_failure_propagates_error(make_installable, mock_utils, kbot_2026) -> None:
    mock_utils["apply_rules"].side_effect = OSError("layout failed")

    with pytest.raises(OSError, match="layout failed"):
        make_installable(("productA",)).install()


def test_install_valid_layout_failure_still_writes_registry(make_installable, mock_utils, kbot_2026) -> None:
    mock_utils["apply_rules"].side_effect = OSError("layout failed")

    with contextlib.suppress(OSError):
        make_installable(("productA",)).install()

    mock_utils["setup_products_registry"].assert_called_once()


# --- kbot_version ---


def test_kbotversion_valid_reads_installed_kbot_description(
    make_installable, mocker: MockerFixture, tmp_path: Path
) -> None:
    description = tmp_path / "installer" / "kbot" / "description.xml"
    description.parent.mkdir(parents=True)
    description.write_text("<product/>", encoding="utf-8")
    product = mocker.patch("installable.workarea_installable.Product", autospec=True)
    product.from_xml_file.return_value.version = Version("2026.01")

    assert compare("eq", make_installable().kbot_version(), Version("2026.01"))


def test_kbotversion_valid_parses_description_of_kbot(make_installable, mocker: MockerFixture, tmp_path: Path) -> None:
    description = tmp_path / "installer" / "kbot" / "description.xml"
    description.parent.mkdir(parents=True)
    description.write_text("<product/>", encoding="utf-8")
    product = mocker.patch("installable.workarea_installable.Product", autospec=True)

    make_installable().kbot_version()

    product.from_xml_file.assert_called_once_with(description)


def test_kbotversion_valid_missing_kbot_is_empty(make_installable) -> None:
    assert compare("eq", make_installable().kbot_version(), Version.empty())


def test_kbot2026_valid_threshold_constant() -> None:
    assert compare("eq", KBOT_2026_01, Version("2026.01"))


# --- clear ---


def test_clear_valid_clears_work_root(make_installable, mock_utils, tmp_path: Path) -> None:
    make_installable().clear()

    mock_utils["clear_workarea"].assert_called_once_with(tmp_path / "work")


# --- pythonpath / runtime_env ---


def test_pythonpath_valid_joins_resolved_runtime_paths(make_installable, tmp_path: Path) -> None:
    expected = os.pathsep.join(
        [str((tmp_path / "work" / "core" / "python").resolve()), str((tmp_path / "work" / "rest").resolve())]
    )

    assert compare("eq", make_installable().pythonpath(), expected)


def test_runtimeenv_invalid_missing_runtime_paths_raise(make_installable) -> None:
    with pytest.raises(FileNotFoundError):
        make_installable().runtime_env()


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


def test_runtimeenv_valid_sets_pythonpath(ready_installable: WorkareaInstallable) -> None:
    assert compare("eq", ready_installable.runtime_env()["PYTHONPATH"], ready_installable.pythonpath())


def test_runtimeenv_valid_copies_current_environment(
    ready_installable: WorkareaInstallable, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KBOT_UNIT_MARKER", "1")

    assert compare("eq", ready_installable.runtime_env()["KBOT_UNIT_MARKER"], "1")


def test_runtimeenv_valid_does_not_mutate_environ(ready_installable: WorkareaInstallable) -> None:
    assert compare("is_not", ready_installable.runtime_env(), os.environ)


# --- model defaults ---


def test_workareainstallable_valid_default_update_mode_is_false(make_installable) -> None:
    assert compare("is", make_installable().update_mode, False)


def test_workareainstallable_valid_default_runtime_pythonpath(make_installable) -> None:
    assert compare("eq", make_installable().runtime_pythonpath, [Path("core/python"), Path("rest")])


def test_workareainstallable_valid_workarea_is_kept(make_installable) -> None:
    assert compare("eq", isinstance(make_installable().workarea, Workarea), True)
