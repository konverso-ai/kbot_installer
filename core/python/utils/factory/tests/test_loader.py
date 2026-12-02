"""Tests for utils.factory.loader."""

from types import SimpleNamespace

import pytest

from utils.factory.loader import (
    factory_class,
    factory_function,
    factory_method,
    factory_object,
)
from utils.utils_for_unit_tests import compare


def test_factoryfunction_valid_returns_attribute(mocker) -> None:
    marker = object()
    mock_importlib = mocker.patch("utils.factory.loader.importlib", autospec=True)
    mock_importlib.import_module.return_value = SimpleNamespace(Attr=marker)
    assert compare("is", factory_function("some.module", "Attr"), marker)


def test_factoryfunction_valid_imports_given_module(mocker) -> None:
    mock_importlib = mocker.patch("utils.factory.loader.importlib", autospec=True)
    mock_importlib.import_module.return_value = SimpleNamespace(Attr=1)
    factory_function("some.module", "Attr")
    mock_importlib.import_module.assert_called_once_with("some.module")


@pytest.mark.parametrize(
    ("side_effect", "module", "expected"),
    [
        pytest.param(ImportError("nope"), None, ImportError, id="missing_module"),
        pytest.param(None, SimpleNamespace(), AttributeError, id="missing_attribute"),
    ],
)
def test_factoryfunction_invalid_raises(mocker, side_effect, module, expected) -> None:
    mock_importlib = mocker.patch("utils.factory.loader.importlib", autospec=True)
    mock_importlib.import_module.side_effect = side_effect
    mock_importlib.import_module.return_value = module
    with pytest.raises(expected):
        factory_function("some.module", "Attr")


def test_factoryclass_valid_returns_resolved_class(
    mock_factory_function, mock_build_module_name, mock_build_class_name
) -> None:
    mock_factory_function.return_value = "resolved"
    assert compare("eq", factory_class("name", "pkg"), "resolved")


def test_factoryclass_valid_looks_up_package_module_and_class(
    mock_factory_function, mock_build_module_name, mock_build_class_name
) -> None:
    factory_class("name", "pkg")
    mock_factory_function.assert_called_once_with("pkg.mod_pkg", "ModPkg")


def test_factoryclass_valid_builds_module_name(
    mock_factory_function, mock_build_module_name, mock_build_class_name
) -> None:
    factory_class("name", "pkg")
    mock_build_module_name.assert_called_once_with("name", "pkg")


def test_factoryclass_valid_builds_class_name(
    mock_factory_function, mock_build_module_name, mock_build_class_name
) -> None:
    factory_class("name", "pkg")
    mock_build_class_name.assert_called_once_with("name", "pkg")


def test_factoryclass_invalid_propagates_import_error(
    mock_factory_function, mock_build_module_name, mock_build_class_name
) -> None:
    mock_factory_function.side_effect = ImportError("nope")
    with pytest.raises(ImportError):
        factory_class("name", "pkg")


def test_factoryobject_valid_returns_instance(
    mocker, mock_factory_function, mock_build_module_name, mock_build_class_name
) -> None:
    cls = mocker.create_autospec(lambda **kwargs: None, return_value="instance")
    mock_factory_function.return_value = cls
    assert compare("eq", factory_object("name", "pkg", a=1), "instance")


def test_factoryobject_valid_passes_kwargs_to_constructor(
    mocker, mock_factory_function, mock_build_module_name, mock_build_class_name
) -> None:
    cls = mocker.create_autospec(lambda **kwargs: None)
    mock_factory_function.return_value = cls
    factory_object("name", "pkg", a=1, b=2)
    cls.assert_called_once_with(a=1, b=2)


def test_factoryobject_valid_looks_up_package_module_and_class(
    mocker, mock_factory_function, mock_build_module_name, mock_build_class_name
) -> None:
    mock_factory_function.return_value = mocker.create_autospec(lambda **kwargs: None)
    factory_object("name", "pkg")
    mock_factory_function.assert_called_once_with("pkg.mod_pkg", "ModPkg")


def test_factoryobject_invalid_propagates_constructor_type_error(
    mocker, mock_factory_function, mock_build_module_name, mock_build_class_name
) -> None:
    mock_factory_function.return_value = mocker.create_autospec(lambda **kwargs: None, side_effect=TypeError("bad"))
    with pytest.raises(TypeError):
        factory_object("name", "pkg", bad=1)


def test_factorymethod_valid_delegates_kwargs_to_factory_object(mocker) -> None:
    mock_factory_object = mocker.patch(
        "utils.factory.loader.factory_object", autospec=True
    )
    factory_method("name", "pkg", a=1)
    mock_factory_object.assert_called_once_with("name", "pkg", a=1)


def test_factorymethod_valid_returns_factory_object_result(mocker) -> None:
    mocker.patch(
        "utils.factory.loader.factory_object", autospec=True, return_value="instance"
    )
    assert compare("eq", factory_method("name", "pkg"), "instance")


def test_factorymethod_invalid_propagates_type_error(mocker) -> None:
    mocker.patch(
        "utils.factory.loader.factory_object",
        autospec=True,
        side_effect=TypeError("bad"),
    )
    with pytest.raises(TypeError):
        factory_method("name", "pkg", bad=1)
