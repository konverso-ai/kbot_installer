"""Tests for security.vault.base."""

import pytest

from security.vault.base import VaultBase
from utils.utils_for_unit_tests import compare


class _DummyVault(VaultBase):
    """Minimal concrete VaultBase used to exercise the abstract interface."""

    def get(self, key: str) -> str:
        _, key_in_vault = self.parse_key(key)
        return f"value-for-{key_in_vault}"


def test_vaultbase_valid_subclass_implements_get() -> None:
    assert compare("eq", _DummyVault().get("my-vault::db-password"), "value-for-db-password")


def test_vaultbase_invalid_abstract_class_cannot_be_instantiated() -> None:
    with pytest.raises(TypeError):
        VaultBase()


def test_set_invalid_is_read_only_by_default() -> None:
    with pytest.raises(NotImplementedError, match="_DummyVault is read-only"):
        _DummyVault().set("my-vault::db-password", "value")


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        pytest.param("my-vault::db-password", ("my-vault", "db-password"), id="two-parts"),
        pytest.param("my-vault::folder::db-password", ("my-vault", "folder::db-password"), id="first-separator-only"),
    ],
)
def test_parsekey_valid_splits_vault_name_and_key(key: str, expected: tuple[str, str]) -> None:
    assert compare("eq", VaultBase.parse_key(key), expected)


@pytest.mark.parametrize(
    "key",
    ["no-separator-at-all", "::missing-vault-name", "missing-key-in-vault::", ""],
)
def test_parsekey_invalid_raises_value_error(key: str) -> None:
    with pytest.raises(ValueError, match="Invalid vault key"):
        VaultBase.parse_key(key)


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ('{"field": "text"}', "text"),
        ('{"field": 5432}', "5432"),
        ('{"field": true}', "true"),
        ('{"field": {"nested": 1}}', '{"nested": 1}'),
    ],
)
def test_readjsonfield_valid_returns_field_as_string(content: str, expected: str) -> None:
    assert compare("eq", VaultBase.read_json_field(content, "field", "my-secret"), expected)


@pytest.mark.parametrize(
    ("content", "error", "match"),
    [
        ("not json", RuntimeError, "is not valid JSON"),
        ('["field"]', TypeError, "must be a JSON object"),
        ('{"other": "x"}', RuntimeError, "Field 'field' not found in secret 'my-secret'"),
    ],
)
def test_readjsonfield_invalid_raises(content: str, error: type[Exception], match: str) -> None:
    with pytest.raises(error, match=match):
        VaultBase.read_json_field(content, "field", "my-secret")


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        pytest.param(None, '{"field": "new"}', id="no-content"),
        pytest.param('{"other": 1}', '{"other": 1, "field": "new"}', id="keeps-other-fields"),
        pytest.param('{"field": "old"}', '{"field": "new"}', id="replaces-field"),
    ],
)
def test_writejsonfield_valid_sets_field(content: str | None, expected: str) -> None:
    assert compare("eq", VaultBase.write_json_field(content, "field", "new", "my-secret"), expected)


@pytest.mark.parametrize(
    ("content", "error"),
    [
        pytest.param("not json", RuntimeError, id="not-json"),
        pytest.param("[1]", TypeError, id="not-object"),
    ],
)
def test_writejsonfield_invalid_raises(content: str, error: type[Exception]) -> None:
    with pytest.raises(error):
        VaultBase.write_json_field(content, "field", "new", "my-secret")
