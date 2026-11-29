"""Integration tests: WorkareaUpdatable modes against real files under tmp_path."""

from pathlib import Path

import pytest
from installable.workarea_installable import WorkareaInstallable
from pytest_mock import MockerFixture
from updatable.factory import UpdatableName
from updatable.workarea_updatable import WorkareaUpdatable
from utils.utils_for_unit_tests import compare


@pytest.fixture(autouse=True)
def mock_install(mocker: MockerFixture):  # noqa: ANN201
    """Skip the real WorkareaInstallable.install().

    Replaces: installable.workarea_installable.WorkareaInstallable.install.
    Kind: mock.
    Behaviour: returns ``None``.
    Not exercised: the workarea rules application (covered by installable tests).
    Scope: function.

    Returns:
        The patched method.

    """
    return mocker.patch.object(WorkareaInstallable, "install", autospec=True)


def test_workareaupdatable_valid_strict_empties_work_root(broken_work_root: Path, make_installable) -> None:
    WorkareaUpdatable(installable=make_installable(), mode=UpdatableName.STRICT)()

    assert compare("eq", list(broken_work_root.iterdir()), [])


def test_workareaupdatable_valid_repair_removes_broken_link(broken_work_root: Path, make_installable) -> None:
    WorkareaUpdatable(installable=make_installable(), mode=UpdatableName.REPAIR)()

    assert compare("eq", (broken_work_root / "broken_link").is_symlink(), False)


def test_workareaupdatable_valid_interactive_removes_confirmed_broken_link(
    broken_work_root: Path, make_installable, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("builtins.input", lambda _prompt: "y")

    WorkareaUpdatable(installable=make_installable(), mode=UpdatableName.INTERACTIVE)()

    assert compare("eq", (broken_work_root / "broken_link").is_symlink(), False)


def test_workareaupdatable_valid_smooth_keeps_work_root(broken_work_root: Path, make_installable) -> None:
    WorkareaUpdatable(installable=make_installable(), mode=UpdatableName.SMOOTH)()

    assert compare("eq", (broken_work_root / "stray.txt").exists(), True)


@pytest.mark.parametrize("mode", list(UpdatableName))
def test_workareaupdatable_valid_reinstalls_after_each_mode(
    mode: UpdatableName, broken_work_root: Path, make_installable, mock_install, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("builtins.input", lambda _prompt: "y")

    WorkareaUpdatable(installable=make_installable(), mode=mode)()

    mock_install.assert_called_once()
