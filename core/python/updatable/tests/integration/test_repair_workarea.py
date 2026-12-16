"""Integration tests: RepairUpdatable against real links under tmp_path."""

from pathlib import Path

from updatable.factory import UpdatableName
from updatable.repair_updatable import RepairUpdatable
from updatable.workarea_updatable import WorkareaUpdatable
from utils.utils_for_unit_tests import compare


def test_repair_valid_keeps_only_regular_files_and_external_links(linked_tree: Path, make_workarea) -> None:
    RepairUpdatable(make_workarea())()

    remaining = sorted(path.relative_to(linked_tree).as_posix() for path in linked_tree.rglob("*"))
    assert compare("eq", remaining, ["core", "core/local.py", "external_link"])


def test_repair_valid_keeps_external_link(linked_tree: Path, make_workarea) -> None:
    RepairUpdatable(make_workarea())()

    assert compare("eq", (linked_tree / "external_link").is_symlink(), True)


def test_repair_valid_keeps_product_sources(linked_tree: Path, tmp_path: Path, make_workarea) -> None:
    RepairUpdatable(make_workarea())()

    assert compare("eq", (tmp_path / "git" / "kbot" / "mod.py").read_text(), "kbot")


def test_repair_valid_relinks_path_to_higher_priority_product(tmp_path: Path, make_installable) -> None:
    """Regression: after an upgrade, a still-valid link must move to the product that now wins the path."""
    installer = tmp_path / "installer"
    (installer / "custo" / "core").mkdir(parents=True)
    (installer / "kbot" / "core").mkdir(parents=True)
    (installer / "kbot" / "core" / "mod.py").write_text("kbot")
    products = [Path("custo"), Path("kbot")]
    make_installable(products).install()
    (installer / "custo" / "core" / "mod.py").write_text("custo")

    WorkareaUpdatable(installable=make_installable(products), mode=UpdatableName.REPAIR)()

    assert compare("eq", (tmp_path / "work" / "core" / "mod.py").read_text(), "custo")

