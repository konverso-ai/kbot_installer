"""Tests for workarea.rules_config module."""

from pathlib import Path
from unittest.mock import sentinel

import pytest
from utils.utils_for_unit_tests import compare
from workarea import rules_config
from workarea.rules_config import _resolve_default_rules_path, load_default_rules


@pytest.fixture
def mock_rules(mocker):
    """Provide the WorkareaRules class used by ``workarea.rules_config``.

    Replaces: workarea.rules_config.WorkareaRules.
    Kind: mock.
    Behaviour: ``from_json`` returns two sentinel rules.
    Not exercised: real JSON parsing.
    Scope: function.

    Returns:
        The patched class.

    """
    cls = mocker.patch("workarea.rules_config.WorkareaRules", autospec=True)
    cls.from_json.return_value = [sentinel.first, sentinel.second]
    return cls


def test_loaddefaultrules_valid_returns_parsed_rules(mock_rules, tmp_path: Path) -> None:
    """It returns the rules parsed from the file, in order."""
    rules_path = tmp_path / "rules.json"
    rules_path.write_text("[]", encoding="utf-8")

    assert compare("eq", load_default_rules(rules_path), [sentinel.first, sentinel.second])


def test_loaddefaultrules_valid_parses_file_content(mock_rules, tmp_path: Path) -> None:
    """It parses the content of the given file."""
    rules_path = tmp_path / "rules.json"
    rules_path.write_text('[{"a": 1}]', encoding="utf-8")

    load_default_rules(rules_path)

    mock_rules.from_json.assert_called_once_with('[{"a": 1}]')


def test_loaddefaultrules_valid_defaults_to_default_rules_path(mock_rules, tmp_path: Path, monkeypatch) -> None:
    """It reads DEFAULT_RULES_PATH when no path is given."""
    rules_path = tmp_path / "rules.json"
    rules_path.write_text("default", encoding="utf-8")
    monkeypatch.setattr(rules_config, "DEFAULT_RULES_PATH", rules_path)

    load_default_rules()

    mock_rules.from_json.assert_called_once_with("default")


@pytest.mark.parametrize(
    ("module_parts", "rules_parts"),
    [
        pytest.param(("core", "python", "workarea"), ("conf", "rules.json"), id="dev"),
        pytest.param(("core", "python", "workarea"), ("installer", "kbot_installer", "conf", "rules.json"), id="installed"),
    ],
)
def test_resolvedefaultrulespath_valid_finds_layout(tmp_path: Path, monkeypatch, module_parts, rules_parts) -> None:
    """It finds the rules file in the dev or installed layout."""
    module_path = tmp_path.joinpath(*module_parts, "rules_config.py")
    rules_file = tmp_path.joinpath(*rules_parts)
    rules_file.parent.mkdir(parents=True)
    rules_file.write_text("[]")
    module_path.parent.mkdir(parents=True)
    module_path.write_text("")
    monkeypatch.setattr(rules_config, "__file__", str(module_path))

    assert compare("eq", _resolve_default_rules_path(), rules_file.resolve())


def test_resolvedefaultrulespath_invalid_missing_file_raises(tmp_path: Path, monkeypatch) -> None:
    """It raises FileNotFoundError when no rules file exists above the module."""
    module_path = tmp_path / "isolated" / "rules_config.py"
    module_path.parent.mkdir(parents=True)
    module_path.write_text("")
    monkeypatch.setattr(rules_config, "__file__", str(module_path))

    with pytest.raises(FileNotFoundError):
        _resolve_default_rules_path()
