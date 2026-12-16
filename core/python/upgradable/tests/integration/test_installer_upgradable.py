"""Integration tests for InstallerUpgradable: the git steps run on real local clones."""

from collections.abc import Callable
from pathlib import Path

import pytest
from dulwich.repo import Repo

from git.versioner.dulwich_versioner import DulwichVersioner
from upgradable.errors import UpgradeError
from upgradable.installer_upgradable import InstallerUpgradable
from utils.utils_for_unit_tests import compare


def test_check_valid_reports_uncommitted_changes_of_a_working_copy(
    make_clone: Callable[..., Path], make_upgrade: Callable[..., InstallerUpgradable]
) -> None:
    demo = make_clone("demo", "2025.03", base="release-2025.03-dev", extra_branches=("release-2026.01-dev",))
    (demo / "README").write_text("local edit", encoding="utf-8")

    with pytest.raises(UpgradeError, match=r"demo: Uncommitted changes: README"):
        make_upgrade().check()


def test_check_invalid_reports_a_copy_with_neither_target_nor_default_branch(
    make_clone: Callable[..., Path], make_upgrade: Callable[..., InstallerUpgradable]
) -> None:
    demo = make_clone("demo", "2025.03", base="release-2025.03-dev")
    with Repo(str(demo)) as repo:
        repo.refs.remove_if_equals(b"refs/remotes/origin/HEAD", None)

    with pytest.raises(UpgradeError, match=r"none of the branches 'release-2026\.01-dev'"):
        make_upgrade().check()


def test_apply_valid_moves_a_working_copy_to_the_release_branch(
    make_clone: Callable[..., Path], make_upgrade: Callable[..., InstallerUpgradable]
) -> None:
    demo = make_clone("demo", "2025.03", base="release-2025.03-dev", extra_branches=("release-2026.01-dev",))
    upgrade = make_upgrade()
    upgrade.check()

    upgrade.apply()

    assert compare("eq", DulwichVersioner().current_branch(demo), "release-2026.01-dev")


def test_apply_valid_prefers_the_explicit_branch(
    make_clone: Callable[..., Path], make_upgrade: Callable[..., InstallerUpgradable]
) -> None:
    demo = make_clone("demo", "2025.03", base="release-2025.03-dev", extra_branches=("KB-1", "release-2026.01-dev"))
    upgrade = make_upgrade(branch="KB-1")
    upgrade.check()

    upgrade.apply()

    assert compare("eq", DulwichVersioner().current_branch(demo), "KB-1")


def test_apply_valid_falls_back_to_the_origin_default_branch(
    make_clone: Callable[..., Path], make_upgrade: Callable[..., InstallerUpgradable]
) -> None:
    demo = make_clone("demo", "2025.03", base="main", extra_branches=("release-2025.03-dev",))
    upgrade = make_upgrade()
    upgrade.check()

    upgrade.apply()

    assert compare("eq", DulwichVersioner().current_branch(demo), "main")


def test_check_valid_notes_the_default_branch_fallback(
    make_clone: Callable[..., Path], make_upgrade: Callable[..., InstallerUpgradable]
) -> None:
    make_clone("demo", "2025.03", base="main", extra_branches=("release-2025.03-dev",))
    upgrade = make_upgrade()

    upgrade.check()

    assert compare("eq", upgrade.notes, ["demo: branch 'release-2026.01-dev' not found, using default branch 'main'"])


def test_apply_valid_keeps_a_symlinked_product_with_force(
    tmp_path: Path, installer: Path, make_clone: Callable[..., Path], make_upgrade: Callable[..., InstallerUpgradable]
) -> None:
    make_clone("demo", "2025.03", base="release-2025.03-dev", extra_branches=("release-2026.01-dev",))
    source = tmp_path / "git" / "linked"
    source.mkdir(parents=True)
    (source / "description.xml").write_text('<product name="linked" version="2025.03" type="solution"/>', encoding="utf-8")
    (installer / "linked").symlink_to(source)
    upgrade = make_upgrade(force=True)
    upgrade.check()

    upgrade.apply()

    assert compare("eq", (installer / "linked").is_symlink(), True)
