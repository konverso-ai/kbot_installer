"""Tests for updatable.strict_updatable module."""

from unittest.mock import NonCallableMagicMock

from pytest_mock import MockerFixture
from updatable.strict_updatable import StrictUpdatable


def test_strictupdatable_valid_call_clears_work_root(
    mocker: MockerFixture, stub_workarea: NonCallableMagicMock
) -> None:
    clear = mocker.patch("updatable.strict_updatable.clear_workarea", autospec=True)

    StrictUpdatable(stub_workarea)()

    clear.assert_called_once_with(stub_workarea.work_root)
