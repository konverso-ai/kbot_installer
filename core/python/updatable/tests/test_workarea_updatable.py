"""Tests for updatable.workarea_updatable module."""

from unittest.mock import create_autospec

import pytest
from installable.workarea_installable import WorkareaInstallable
from pytest_mock import MockerFixture
from updatable.factory import UpdatableName
from updatable.workarea_updatable import WorkareaUpdatable
from utils.utils_for_unit_tests import compare

# --- workarea_updatable ---


@pytest.fixture
def mock_installable() -> WorkareaInstallable:
    """Provide an autospec WorkareaInstallable.

    Replaces: installable.workarea_installable.WorkareaInstallable (instance).
    Kind: mock.
    Behaviour: ``install()`` returns ``None``; ``workarea`` is the sentinel string ``"workarea"``.
    Not exercised: the real installation of the workarea.
    Scope: function (calls are asserted).

    Returns:
        The mock installable.

    """
    installable = create_autospec(WorkareaInstallable, instance=True)
    installable.workarea = "workarea"
    return installable


@pytest.fixture
def mock_add_updatable(mocker: MockerFixture):  # noqa: ANN201
    """Patch the strategy factory used by WorkareaUpdatable.

    Replaces: updatable.workarea_updatable.add_updatable.
    Kind: mock.
    Behaviour: returns a callable strategy mock.
    Not exercised: the strategy lookup by name.
    Scope: function (calls are asserted).

    Returns:
        The patched factory.

    """
    return mocker.patch("updatable.workarea_updatable.add_updatable", autospec=True)


@pytest.mark.parametrize("mode", [UpdatableName.STRICT, UpdatableName.REPAIR, UpdatableName.INTERACTIVE])
def test_workareaupdatable_valid_call_builds_strategy_for_mode(
    mode: UpdatableName, mock_installable: WorkareaInstallable, mock_add_updatable
) -> None:
    WorkareaUpdatable(installable=mock_installable, mode=mode)()

    mock_add_updatable.assert_called_once_with(name=mode.value, workarea="workarea")


def test_workareaupdatable_valid_call_runs_strategy(mock_installable: WorkareaInstallable, mock_add_updatable) -> None:
    WorkareaUpdatable(installable=mock_installable, mode=UpdatableName.STRICT)()

    mock_add_updatable.return_value.assert_called_once_with()


def test_workareaupdatable_valid_call_smooth_skips_strategy(
    mock_installable: WorkareaInstallable, mock_add_updatable
) -> None:
    WorkareaUpdatable(installable=mock_installable, mode=UpdatableName.SMOOTH)()

    mock_add_updatable.assert_not_called()


@pytest.mark.parametrize("mode", list(UpdatableName))
def test_workareaupdatable_valid_call_reinstalls(
    mode: UpdatableName, mock_installable: WorkareaInstallable, mock_add_updatable
) -> None:
    WorkareaUpdatable(installable=mock_installable, mode=mode)()

    mock_installable.install.assert_called_once_with()


def test_workareaupdatable_valid_init_stores_mode(mock_installable: WorkareaInstallable) -> None:
    updatable = WorkareaUpdatable(installable=mock_installable, mode=UpdatableName.REPAIR)

    assert compare("eq", updatable.mode, UpdatableName.REPAIR)
