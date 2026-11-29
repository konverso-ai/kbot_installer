"""Tests for security.vault.registry: kbot vault names registered on first request."""

import pytest

from security.vault import registry as registry_module
from security.vault.registry import VaultRegistry
from utils.utils_for_unit_tests import compare


def test_registry_valid_is_a_singleton() -> None:
    assert compare("is", VaultRegistry(), VaultRegistry())


def test_registry_valid_singleton_shares_its_vaults(mock_builder) -> None:
    vault = VaultRegistry().get("OCIVAULT")

    assert compare("is", VaultRegistry().get("OCIVAULT"), vault)


def test_get_valid_builds_the_vault_on_first_call(mock_builder, mock_vault) -> None:
    assert compare("is", VaultRegistry().get("OCIVAULT"), mock_vault)


def test_get_valid_returns_the_registered_vault_on_second_call(mock_builder) -> None:
    registry = VaultRegistry()
    first = registry.get("OCIVAULT")

    assert compare("is", registry.get("OCIVAULT"), first)


def test_get_valid_builds_the_vault_only_once(mock_builder) -> None:
    registry = VaultRegistry()
    registry.get("OCIVAULT", resolve_secret_id=str)
    registry.get("OCIVAULT", resolve_secret_id=repr)

    mock_builder.assert_called_once_with(resolve_secret_id=str)


@pytest.mark.parametrize(
    ("name", "kwargs", "expected"),
    [
        pytest.param("VARIABLE", {}, ("environment", {}), id="variable"),
        pytest.param("VALUE", {}, ("value", {}), id="value"),
        pytest.param("ALIAS", {"get_config": 1}, ("alias", {"get_config": 1}), id="alias"),
        pytest.param("SECRET", {"vault": 2}, ("secret", {"vault": 2}), id="secret"),
    ],
)
def test_get_valid_builds_the_matching_builtin_vault(mocker, name, kwargs, expected) -> None:
    mock_factory = mocker.patch("security.vault.registry.factory", autospec=True)

    VaultRegistry().get(name, **kwargs)

    mock_factory.add_vault.assert_called_once_with(expected[0], **expected[1])


def test_get_valid_failed_build_is_retried(failed_once_registry, mock_vault) -> None:
    assert compare("is", failed_once_registry.get("AZUREKEYVAULT"), mock_vault)


def test_get_valid_failed_build_registers_nothing(failed_once_registry) -> None:
    assert compare("eq", failed_once_registry._vaults, {})


def test_get_invalid_unknown_vault_raises_key_error() -> None:
    with pytest.raises(KeyError):
        VaultRegistry().get("UNKNOWN")


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        pytest.param("AZUREKEYVAULT", True, id="known"),
        pytest.param("UNKNOWN", False, id="unknown"),
    ],
)
def test_contains_valid_tells_kbot_vault_names(name: str, expected: bool) -> None:
    assert compare("eq", name in VaultRegistry(), expected)


def test_contains_valid_does_not_build_the_vault(mocker) -> None:
    builder = mocker.create_autospec(lambda: None)
    mocker.patch.dict(registry_module._BUILDERS, {"AZUREKEYVAULT": builder})

    _ = "AZUREKEYVAULT" in VaultRegistry()

    builder.assert_not_called()


def test_get_valid_concurrent_first_requests_build_once(mock_builder, concurrent_get) -> None:
    assert compare("eq", mock_builder.call_count, 1)


def test_get_valid_concurrent_first_requests_return_the_same_vault(mock_vault, concurrent_get) -> None:
    assert compare("eq", concurrent_get, [mock_vault, mock_vault])
