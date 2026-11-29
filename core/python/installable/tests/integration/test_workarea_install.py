"""Integration tests: WorkareaInstallable lays out a real workarea under tmp_path."""

import contextlib
from pathlib import Path

import pytest
from pytest_mock import MockerFixture
from utils.utils_for_unit_tests import compare

# --- legacy layout (no kbot installed) ---


@pytest.mark.parametrize(
    "relative_path",
    ["conf/kbot.conf", "logs/httpd", "var/pkl/storage", "products"],
)
def test_install_valid_legacy_creates_runtime_layout(
    relative_path: str, make_installable, stub_static_assets, tmp_path: Path
) -> None:
    make_installable().install()

    assert compare("eq", (tmp_path / "work" / relative_path).exists(), True)


def test_install_valid_links_rule_sources_of_existing_product(
    product_a: Path, make_installable, stub_static_assets, tmp_path: Path
) -> None:
    make_installable(("productA",)).install()

    link = tmp_path / "work" / "core" / "file.py"
    assert compare("eq", link.resolve(), (product_a / "core" / "file.py").resolve())


def test_install_valid_rule_link_is_a_symlink(product_a: Path, make_installable, stub_static_assets, tmp_path: Path) -> None:
    make_installable(("productA",)).install()

    assert compare("is", (tmp_path / "work" / "core" / "file.py").is_symlink(), True)


def test_install_valid_relative_roots_produce_valid_links(
    product_a: Path, make_installable, stub_static_assets, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regression: a relative installer root must not yield broken links."""
    monkeypatch.chdir(tmp_path)

    make_installable(("productA",), relative=True).install()

    assert compare("eq", (tmp_path / "work" / "core" / "file.py").read_text(), "data")


def test_install_valid_skips_products_missing_from_installer(make_installable, stub_static_assets, tmp_path: Path) -> None:
    make_installable(("missing",)).install()

    assert compare("is", (tmp_path / "work" / "core").exists(), False)


def test_install_valid_legacy_symlinks_declared_products(
    product_a: Path, make_installable, stub_static_assets, tmp_path: Path
) -> None:
    make_installable(("productA",)).install()

    assert compare("eq", (tmp_path / "work" / "products" / "productA").resolve(), product_a.resolve())


def test_install_valid_forwards_resolved_product_roots_to_tests_dir_cleanup(
    product_a: Path, make_installable, stub_static_assets, stub_tests_dir_cleanup, tmp_path: Path
) -> None:
    """Regression: cleanup_unused_tests_dir must receive full product roots, not bare names."""
    cleanup = stub_tests_dir_cleanup

    make_installable(("productA",)).install()

    cleanup.assert_called_once_with(tmp_path / "work", [product_a], interactive=False)


# --- clear ---


@pytest.fixture
def dirty_work_root(tmp_path: Path) -> Path:
    """Create a work root with a file, a nested directory and a symlink to an outside file.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``link_target.txt`` lives outside the work root.
    Not exercised: nothing.
    Scope: function.

    Returns:
        The work root.

    """
    work_root = tmp_path / "work"
    work_root.mkdir()
    (work_root / "file.txt").write_text("data")
    (work_root / "a_dir").mkdir()
    (work_root / "a_dir" / "nested.txt").write_text("nested")
    target = tmp_path / "link_target.txt"
    target.write_text("target")
    (work_root / "link").symlink_to(target)
    return work_root


def test_clear_valid_empties_work_root(dirty_work_root: Path, make_installable) -> None:
    make_installable().clear()

    assert compare("eq", list(dirty_work_root.iterdir()), [])


def test_clear_valid_keeps_work_root_directory(dirty_work_root: Path, make_installable) -> None:
    make_installable().clear()

    assert compare("is", dirty_work_root.exists(), True)


def test_clear_valid_keeps_symlink_target(dirty_work_root: Path, make_installable, tmp_path: Path) -> None:
    make_installable().clear()

    assert compare("is", (tmp_path / "link_target.txt").exists(), True)


# --- kbot version layouts ---


@pytest.mark.parametrize("version", ["2026.01", "2026.01.3", "2027.01"])
def test_install_valid_2026_has_no_products_dir(
    version: str, write_kbot, make_installable, stub_static_assets, tmp_path: Path
) -> None:
    write_kbot(version)

    make_installable(("kbot",)).install()

    assert compare("is", (tmp_path / "work" / "products").exists(), False)


def test_install_valid_2026_has_no_conf_dir(write_kbot, make_installable, stub_static_assets, tmp_path: Path) -> None:
    write_kbot("2026.01")

    make_installable(("kbot",)).install()

    assert compare("is", (tmp_path / "work" / "conf").exists(), False)


def test_install_valid_2026_registry_lists_kbot(write_kbot, make_installable, stub_static_assets, registry) -> None:
    """Regression: kbot's get_variable reads kbot.env only for products listed in var/products.json."""
    write_kbot("2026.01")

    make_installable(("kbot",)).install()

    assert compare("eq", [entry["name"] for entry in registry()], ["kbot"])


def test_install_valid_2026_registry_holds_kbot_path(write_kbot, make_installable, stub_static_assets, registry) -> None:
    kbot_dir = write_kbot("2026.01")

    make_installable(("kbot",)).install()

    assert compare("eq", registry()[0]["path"], str(kbot_dir))


def test_install_valid_2025_links_kbot_under_products(
    write_kbot, make_installable, stub_static_assets, tmp_path: Path
) -> None:
    kbot_dir = write_kbot("2025.03")

    make_installable(("kbot",)).install()

    assert compare("eq", (tmp_path / "work" / "products" / "kbot").resolve(), kbot_dir.resolve())


def test_install_valid_2025_writes_default_conf(write_kbot, make_installable, stub_static_assets, tmp_path: Path) -> None:
    write_kbot("2025.03")

    make_installable(("kbot",)).install()

    assert compare("is", (tmp_path / "work" / "conf" / "kbot.conf").is_file(), True)


def test_install_valid_2025_has_no_registry(write_kbot, make_installable, stub_static_assets, tmp_path: Path) -> None:
    write_kbot("2025.03")

    make_installable(("kbot",)).install()

    assert compare("is", (tmp_path / "work" / "var" / "products.json").exists(), False)


@pytest.fixture
def failed_install(write_kbot, make_installable, stub_static_assets, mocker: MockerFixture):  # noqa: ANN201
    """Run an install whose rule application fails.

    Replaces: installable.workarea_installable.apply_rules.
    Kind: mock.
    Behaviour: ``failed_install(version)`` installs kbot ``version`` with ``apply_rules`` raising ``OSError``; the error is swallowed.
    Not exercised: rule application.
    Scope: function.

    Returns:
        The runner.

    """
    mocker.patch("installable.workarea_installable.apply_rules", autospec=True, side_effect=OSError("layout failed"))

    def _run(version: str) -> None:
        write_kbot(version)
        with contextlib.suppress(OSError):
            make_installable(("kbot",)).install()

    return _run


@pytest.mark.parametrize(
    ("version", "marker"),
    [("2026.01", Path("var") / "products.json"), ("2025.03", Path("products") / "kbot")],
)
def test_install_valid_failed_layout_still_leaves_uninstall_marker(
    version: str, marker: Path, failed_install, tmp_path: Path
) -> None:
    """Regression: 'uninstall' only removes a directory holding this marker, so a failed install must keep it."""
    failed_install(version)

    assert compare("is", (tmp_path / "work" / marker).exists(), True)


def test_install_invalid_failed_layout_propagates_error(write_kbot, make_installable, stub_static_assets, mocker: MockerFixture) -> None:
    write_kbot("2026.01")
    mocker.patch("installable.workarea_installable.apply_rules", autospec=True, side_effect=OSError("layout failed"))

    with pytest.raises(OSError, match="layout failed"):
        make_installable(("kbot",)).install()
