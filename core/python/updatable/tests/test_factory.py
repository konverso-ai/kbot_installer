"""Tests for updatable.factory module."""

import pytest
from pytest_mock import MockerFixture
from updatable.factory import UpdatableName, add_updatable
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    ("member", "expected"),
    [
        (UpdatableName.STRICT, "strict"),
        (UpdatableName.SMOOTH, "smooth"),
        (UpdatableName.REPAIR, "repair"),
        (UpdatableName.INTERACTIVE, "interactive"),
    ],
)
def test_updatablename_valid_member_value(member: UpdatableName, expected: str) -> None:
    assert compare("eq", member, expected)


def test_addupdatable_valid_returns_factory_instance(mocker: MockerFixture) -> None:
    built = object()
    mocker.patch("updatable.factory.factory_method", autospec=True, return_value=built)

    assert compare("is", add_updatable("strict", workarea="w"), built)


def test_addupdatable_valid_delegates_to_factory_method(mocker: MockerFixture) -> None:
    factory_method = mocker.patch("updatable.factory.factory_method", autospec=True)

    add_updatable("strict", workarea="w")

    factory_method.assert_called_once_with("strict", "updatable", workarea="w")


def test_addupdatable_invalid_propagates_import_error(mocker: MockerFixture) -> None:
    mocker.patch("updatable.factory.factory_method", autospec=True, side_effect=ImportError)

    with pytest.raises(ImportError):
        add_updatable("unknown")
