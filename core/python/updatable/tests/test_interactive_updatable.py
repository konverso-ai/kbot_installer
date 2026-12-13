"""Tests for updatable.interactive_updatable module."""

from unittest.mock import NonCallableMagicMock

from pytest_mock import MockerFixture
from updatable.interactive_updatable import InteractiveUpdatable


def test_interactiveupdatable_valid_call_repairs_links_interactively(
    mocker: MockerFixture, stub_workarea: NonCallableMagicMock
) -> None:
    repair = mocker.patch("updatable.interactive_updatable.repair_broken_links", autospec=True)

    InteractiveUpdatable(stub_workarea)()

    repair.assert_called_once_with(["link"], interactive=True)


def test_interactiveupdatable_valid_call_scans_every_path(
    mocker: MockerFixture, stub_workarea: NonCallableMagicMock
) -> None:
    mocker.patch("updatable.interactive_updatable.repair_broken_links", autospec=True)

    InteractiveUpdatable(stub_workarea)()

    stub_workarea.work_root.rglob.assert_called_once_with("*")
