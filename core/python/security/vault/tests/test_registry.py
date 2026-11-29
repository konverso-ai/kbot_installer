"""Tests for security.vault.registry: kbot vault names registered on first request."""

import threading

import pytest

from security.vault import registry as registry_module
from security.vault.registry import VaultRegistry
from utils.utils_for_unit_tests import compare


@pytest.fixture(autouse=True)
def _fresh_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    """Give every test its own registry singleton.

    Replaces: ``security.vault.registry.VaultRegistry._instance``.
    Kind: stub.
    Behaviour: the singleton is reset before the test and restored after it.
    Not exercised: sharing the registry between tests.
    Scope: function.
    """
    monkeypatch.setattr(VaultRegistry, "_instance", None)


@pytest.fixture
def mock_builder(mocker, mock_vault):
    """Replace the ``OCIVAULT`` builder of the registry.

    Replaces: ``security.vault.registry._BUILDERS["OCIVAULT"]``.
    Kind: mock.
    Behaviour: returns ``mock_vault``.
    Not exercised: the real vault builders.
    Scope: function.
    """
    builder = mocker.create_autospec(lambda **_kwargs: None, return_value=mock_vault)
    mocker.patch.dict(registry_module._BUILDERS, {"OCIVAULT": builder})
    return builder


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


@pytest.fixture
def failed_once_registry(mocker, mock_vault):
    """Provide a registry whose first ``AZUREKEYVAULT`` build already failed.

    Replaces: ``security.vault.registry._BUILDERS["AZUREKEYVAULT"]``.
    Kind: mock.
    Behaviour: the builder raises ``RuntimeError("boom")`` once (already consumed), then returns ``mock_vault``.
    Not exercised: the real Azure builder.
    Scope: function.
    """
    builder = mocker.create_autospec(lambda: None, side_effect=[RuntimeError("boom"), mock_vault])
    mocker.patch.dict(registry_module._BUILDERS, {"AZUREKEYVAULT": builder})
    registry = VaultRegistry()
    with pytest.raises(RuntimeError, match="boom"):
        registry.get("AZUREKEYVAULT")
    return registry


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


@pytest.fixture
def concurrent_get(mock_builder, mock_vault):
    """Run two concurrent first requests of ``OCIVAULT`` while its build is blocked.

    Replaces: ``security.vault.registry._BUILDERS["OCIVAULT"]`` (via ``mock_builder``).
    Kind: fake.
    Behaviour: the builder blocks until the second request has reached it; returns the results of both.
    Not exercised: the lock of other vault names.
    Scope: function.
    """
    building, release = threading.Event(), threading.Event()

    def slow_builder(**_kwargs):
        building.set()
        release.wait(timeout=5)
        return mock_vault

    mock_builder.side_effect = slow_builder
    results = []
    registry = VaultRegistry()
    first = threading.Thread(target=lambda: results.append(registry.get("OCIVAULT")))
    second = threading.Thread(target=lambda: results.append(registry.get("OCIVAULT")))
    first.start()
    building.wait(timeout=5)
    second.start()
    second.join(timeout=0.2)
    release.set()
    first.join()
    second.join()
    return results


def test_get_valid_concurrent_first_requests_build_once(mock_builder, concurrent_get) -> None:
    assert compare("eq", mock_builder.call_count, 1)


def test_get_valid_concurrent_first_requests_return_the_same_vault(mock_vault, concurrent_get) -> None:
    assert compare("eq", concurrent_get, [mock_vault, mock_vault])
