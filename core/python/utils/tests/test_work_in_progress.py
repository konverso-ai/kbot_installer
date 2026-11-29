"""Tests for utils.work_in_progress module."""

import json

import pytest
from pydantic import ValidationError

from utils.utils_for_unit_tests import compare
from utils.work_in_progress import JsonModel, Setting, Settings


class _Sample(JsonModel):
    name: str
    note: str | None = None
    count: int = 0


@pytest.mark.parametrize(
    ("params", "expected_value"),
    [
        ({"name": "port", "type": "int", "default": 8080}, 8080),
        ({"name": "host", "type": "str", "value": "localhost"}, "localhost"),
        ({"name": "ratio", "type": float, "value": 0.5}, 0.5),
        ({"name": "flag", "type": "bool", "value": False, "default": True}, False),
        ({"name": "tags", "type": "str", "value": ["a", "b"], "multiple": True}, ["a", "b"]),
        ({"name": "mode", "type": "str", "value": "x", "choices": ["x", "y"]}, "x"),
    ],
)
def test_setting_valid_accepts_typed_values(params: dict, expected_value: object) -> None:
    assert compare("eq", Setting(**params).value, expected_value)


@pytest.mark.parametrize(
    ("type_value", "expected"),
    [("int", int), ("str", str), (float, float), ("bool", bool)],
)
def test_setting_valid_resolves_type(type_value: object, expected: type) -> None:
    assert compare("is", Setting(name="n", type=type_value, default=expected()).type, expected)


@pytest.mark.parametrize(
    "params",
    [
        {"name": "port", "type": "int"},
        {"name": "port", "type": "invalid", "default": 1},
        {"name": "port", "type": list, "default": 1},
        {"name": "port", "type": "int", "default": 8080, "choices": ["bad"]},
        {"name": "port", "type": "int", "default": True},
        {"name": "port", "type": "int", "value": "text"},
        {"name": "port", "type": "int", "value": 3, "choices": [1, 2]},
        {"name": "port", "type": "int", "value": 3, "multiple": True},
        {"name": "port", "type": "str", "value": "ab", "multiple": True, "choices": ["a"]},
        {"name": "port", "type": "int", "value": [1, "x"], "multiple": True},
    ],
)
def test_setting_invalid_rejects_bad_configuration(params: dict) -> None:
    with pytest.raises(ValidationError):
        Setting(**params)


def test_setting_valid_value_falls_back_to_default() -> None:
    assert compare("eq", Setting(name="port", type="int", default=1).value, 1)


def test_setting_valid_serializes_type_to_class_name() -> None:
    assert compare("eq", Setting(name="port", type="int", default=1).model_dump()["type"], "int")


def test_setting_valid_repr_lists_fields() -> None:
    setting = Setting(name="port", type="int", default=1)

    assert compare(
        "eq", repr(setting), "Setting(name='port', type=int, value=1, default=1, choices=None, multiple=False)"
    )


@pytest.mark.parametrize(
    ("multiple", "value", "expected"),
    [
        (False, 1, "<Setting 'port' [int / simple] value=1 default=None>"),
        (True, [1], "<Setting 'port' [int / multiple] value=[1] default=None>"),
    ],
)
def test_setting_valid_str_describes_mode(multiple: bool, value: object, expected: str) -> None:
    assert compare("eq", str(Setting(name="port", type="int", value=value, multiple=multiple)), expected)


@pytest.fixture
def make_settings() -> Settings:
    """Settings holding 'port' (int 8080) and 'host' (str 'localhost').

    Replaces: nothing.
    Kind: data.
    Behaviour: built from a list of dicts through `Settings.model_validate`.
    Not exercised: other construction paths.
    Scope: function (mutable object).
    """
    return Settings.model_validate(
        [
            {"name": "port", "type": "int", "default": 8080},
            {"name": "host", "type": "str", "value": "localhost"},
        ]
    )


def test_settings_valid_indexes_list_by_name(make_settings: Settings) -> None:
    assert compare("eq", make_settings["port"].value, 8080)


def test_settings_valid_accepts_setting_instances() -> None:
    settings = Settings.model_validate([Setting(name="port", type="int", default=1)])

    assert compare("eq", list(settings), ["port"])


def test_settings_valid_accepts_mapping() -> None:
    settings = Settings.model_validate({"port": {"name": "port", "type": "int", "default": 1}})

    assert compare("eq", settings["port"].value, 1)


def test_settings_valid_len_counts_settings(make_settings: Settings) -> None:
    assert compare("eq", len(make_settings), 2)


@pytest.mark.parametrize(("key", "expected"), [("host", True), ("missing", False)])
def test_settings_valid_contains_checks_names(make_settings: Settings, key: str, expected: bool) -> None:
    assert compare("eq", key in make_settings, expected)


def test_settings_valid_add_stores_by_name(make_settings: Settings) -> None:
    make_settings.add(Setting(name="debug", type="bool", default=True))

    assert compare("eq", make_settings["debug"].value, True)


def test_settings_valid_setitem_stores_setting(make_settings: Settings) -> None:
    make_settings["other"] = Setting(name="other", type="int", default=2)

    assert compare("in", "other", make_settings)


def test_settings_valid_delitem_removes_setting(make_settings: Settings) -> None:
    del make_settings["port"]

    assert compare("not_in", "port", make_settings)


def test_settings_invalid_getitem_missing_key_raises(make_settings: Settings) -> None:
    with pytest.raises(KeyError):
        make_settings["missing"]


def test_settings_valid_get_returns_setting(make_settings: Settings) -> None:
    assert compare("is", make_settings.get("port"), make_settings["port"])


def test_settings_valid_get_returns_default_when_absent(make_settings: Settings) -> None:
    assert compare("is", make_settings.get("missing"), None)


def test_settings_valid_iterates_names(make_settings: Settings) -> None:
    assert compare("eq", list(make_settings), ["port", "host"])


def test_settings_valid_keys_lists_names(make_settings: Settings) -> None:
    assert compare("eq", list(make_settings.keys()), ["port", "host"])


def test_settings_valid_values_lists_settings(make_settings: Settings) -> None:
    assert compare("eq", [s.name for s in make_settings.values()], ["port", "host"])


def test_settings_valid_items_lists_pairs(make_settings: Settings) -> None:
    assert compare("eq", [k for k, _ in make_settings.items()], ["port", "host"])


def test_settings_valid_str_summarizes_keys(make_settings: Settings) -> None:
    assert compare("eq", str(make_settings), "<Settings [2 setting(s)] keys=['port', 'host']>")


def test_settings_valid_repr_shows_root(make_settings: Settings) -> None:
    assert compare("eq", repr(make_settings).startswith("Settings(root={'port': Setting("), True)


def test_jsonmodel_valid_from_json_builds_instance() -> None:
    assert compare("eq", _Sample.from_json('{"name": "a", "count": 2}'), _Sample(name="a", count=2))


@pytest.mark.parametrize(
    ("indent", "expected"),
    [(None, {"name": "a", "count": 2}), (2, {"name": "a", "count": 2})],
)
def test_jsonmodel_valid_to_json_omits_defaults_and_nulls(indent: int | None, expected: dict) -> None:
    assert compare("eq", json.loads(_Sample(name="a", note=None, count=2).to_json(indent)), expected)


def test_jsonmodel_valid_to_json_indents_when_requested() -> None:
    assert compare("in", "\n  ", _Sample(name="a").to_json(2))
