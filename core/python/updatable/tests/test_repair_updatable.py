"""Tests for updatable.repair_updatable module."""

from unittest.mock import NonCallableMagicMock

from pytest_mock import MockerFixture
from updatable.repair_updatable import RepairUpdatable


def test_repairupdatable_valid_call_removes_installer_links(
    mocker: MockerFixture, stub_workarea: NonCallableMagicMock
) -> None:
    mocker.patch("updatable.repair_updatable.repair_broken_links", autospec=True)
    remove = mocker.patch("updatable.repair_updatable.remove_installer_links", autospec=True)

    RepairUpdatable(stub_workarea)()

    remove.assert_called_once_with(stub_workarea.work_root, stub_workarea.installer_root)


def test_repairupdatable_valid_call_repairs_broken_links(
    mocker: MockerFixture, stub_workarea: NonCallableMagicMock
) -> None:
    mocker.patch("updatable.repair_updatable.remove_installer_links", autospec=True)
    repair = mocker.patch("updatable.repair_updatable.repair_broken_links", autospec=True)

    RepairUpdatable(stub_workarea)()

    repair.assert_called_once_with(["link"])
