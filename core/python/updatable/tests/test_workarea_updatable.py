"""Tests for updatable.workarea_updatable module."""

from unittest.mock import create_autospec

import pytest
from installable.workarea_installable import WorkareaInstallable
from pytest_mock import MockerFixture
from updatable.factory import UpdatableName
from updatable.workarea_updatable import WorkareaUpdatable
from utils.utils_for_unit_tests import compare

# --- workarea_updatable ---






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
