"""Fixtures for the integration tests of the installable package (real files under tmp_path)."""

import contextlib
import json
from pathlib import Path

import pytest
from installable.workarea_installable import WorkareaInstallable
from pytest_mock import MockerFixture
from workarea.rule_action import RuleAction
from workarea.workarea import Workarea
from workarea.workarea_rule import WorkareaRule


@pytest.fixture(autouse=True)
def stub_tests_dir_cleanup(mocker: MockerFixture) -> object:
    """Skip the interactive cleanup of unused test directories.

    Replaces: installable.workarea_installable.cleanup_unused_tests_dir.
    Kind: stub.
    Behaviour: does nothing.
    Not exercised: the cleanup (covered by workarea tests).
    Scope: function.

    Returns:
        The patched function.

    """
    return mocker.patch("installable.workarea_installable.cleanup_unused_tests_dir", autospec=True)


@pytest.fixture
def stub_static_assets(mocker: MockerFixture) -> None:
    """Skip the copy of drf static assets.

    Replaces: installable.workarea_installable.setup_drf_yasg_static, installable.workarea_installable.setup_drf_spectacular_static.
    Kind: stub.
    Behaviour: do nothing.
    Not exercised: static assets setup (covered by workarea tests).
    Scope: function.
    """
    mocker.patch("installable.workarea_installable.setup_drf_yasg_static", autospec=True)
    mocker.patch("installable.workarea_installable.setup_drf_spectacular_static", autospec=True)


@pytest.fixture
def make_installable(tmp_path: Path):  # noqa: ANN201
    """Build a real WorkareaInstallable under tmp_path with a ``core`` LINK rule.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``make_installable(products=(), relative=False)`` uses ``installer`` and ``work`` under tmp_path (relative paths when ``relative``).
    Not exercised: nothing.
    Scope: function.

    Returns:
        The installable factory.

    """

    def _make(products: tuple[str, ...] = (), *, relative: bool = False) -> WorkareaInstallable:
        installer, work = (Path("installer"), Path("work")) if relative else (tmp_path / "installer", tmp_path / "work")
        return WorkareaInstallable(
            workarea=Workarea(
                installer_root=installer,
                work_root=work,
                products=[Path(name) for name in products],
                rules=[WorkareaRule(source=Path("core"), action=RuleAction.LINK)],
            )
        )

    return _make


@pytest.fixture
def product_a(tmp_path: Path) -> Path:
    """Create ``installer/productA/core/file.py``.

    Replaces: nothing.
    Kind: data.
    Behaviour: the file holds ``data``.
    Not exercised: nothing.
    Scope: function.

    Returns:
        The product root.

    """
    root = tmp_path / "installer" / "productA"
    (root / "core").mkdir(parents=True)
    (root / "core" / "file.py").write_text("data")
    return root


@pytest.fixture
def write_kbot(tmp_path: Path):  # noqa: ANN201
    """Install a kbot product description under the installer root.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``write_kbot(version)`` writes ``installer/kbot/description.xml`` and returns the product root.
    Not exercised: nothing.
    Scope: function.

    Returns:
        The writer.

    """

    def _write(version: str) -> Path:
        kbot_dir = tmp_path / "installer" / "kbot"
        kbot_dir.mkdir(parents=True)
        (kbot_dir / "description.xml").write_text(
            f'<product name="kbot" version="{version}" build="" date="" type="framework"/>'
        )
        return kbot_dir

    return _write


@pytest.fixture
def registry(tmp_path: Path):  # noqa: ANN201
    """Read ``work/var/products.json``.

    Replaces: nothing.
    Kind: data.
    Behaviour: returns the parsed registry.
    Not exercised: nothing.
    Scope: function.

    Returns:
        The reader.

    """
    return lambda: json.loads((tmp_path / "work" / "var" / "products.json").read_text(encoding="utf-8"))


# --- moved from test_workarea_install.py ---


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
