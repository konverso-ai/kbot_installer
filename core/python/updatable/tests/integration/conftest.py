"""Fixtures for the integration tests of the updatable package (real files under tmp_path)."""

from pathlib import Path

import pytest
from installable.workarea_installable import WorkareaInstallable
from workarea.rule_action import RuleAction
from workarea.workarea import Workarea
from workarea.workarea_rule import WorkareaRule


@pytest.fixture
def make_workarea(tmp_path: Path):  # noqa: ANN201
    """Build a real Workarea rooted in tmp_path.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``make_workarea(products)`` returns a Workarea with one ``core`` LINK rule.
    Not exercised: nothing.
    Scope: function (files live under tmp_path).

    Returns:
        The workarea factory.

    """

    def _make(products: list[Path] | None = None) -> Workarea:
        return Workarea(
            installer_root=tmp_path / "installer",
            work_root=tmp_path / "work",
            products=products or [],
            rules=[WorkareaRule(source=Path("core"), action=RuleAction.LINK)],
        )

    return _make


@pytest.fixture
def make_installable(make_workarea):  # noqa: ANN001, ANN201
    """Build a real WorkareaInstallable.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``make_installable(products)`` wraps ``make_workarea(products)``.
    Not exercised: nothing.
    Scope: function.

    Returns:
        The installable factory.

    """
    return lambda products=None: WorkareaInstallable(workarea=make_workarea(products))


@pytest.fixture
def linked_tree(tmp_path: Path) -> Path:
    """Create a work root mixing product links, an external link, a broken link and a regular file.

    Replaces: nothing.
    Kind: data.
    Behaviour: product ``kbot`` is a symlink to a git copy; work links point into it.
    Not exercised: nothing.
    Scope: function.

    Returns:
        The work root.

    """
    git_copy = tmp_path / "git" / "kbot"
    git_copy.mkdir(parents=True)
    (git_copy / "mod.py").write_text("kbot")
    installer = tmp_path / "installer"
    installer.mkdir()
    (installer / "kbot").symlink_to(git_copy)
    external = tmp_path / "external.txt"
    external.write_text("external")
    work_root = tmp_path / "work"
    (work_root / "core").mkdir(parents=True)
    (work_root / "core" / "mod.py").symlink_to(installer / "kbot" / "mod.py")
    (work_root / "core" / "relative.py").symlink_to(Path("..") / ".." / "installer" / "kbot" / "mod.py")
    (work_root / "products").symlink_to(installer / "kbot")
    (work_root / "external_link").symlink_to(external)
    (work_root / "broken_link").symlink_to(tmp_path / "missing")
    (work_root / "core" / "local.py").write_text("local")
    return work_root


@pytest.fixture
def broken_work_root(tmp_path: Path) -> Path:
    """Create a work root holding one broken symlink.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``work/broken_link`` points to a missing target; ``work/stray.txt`` is a regular file.
    Not exercised: nothing.
    Scope: function.

    Returns:
        The work root.

    """
    work_root = tmp_path / "work"
    work_root.mkdir()
    (work_root / "broken_link").symlink_to(work_root / "does_not_exist")
    (work_root / "stray.txt").write_text("kept")
    return work_root
