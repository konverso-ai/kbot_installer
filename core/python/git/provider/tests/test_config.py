"""Tests for the config module."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from git.provider import config
from git.provider.config import ProviderConfig, ProvidersConfig, load_default_providers_config
from utils.utils_for_unit_tests import compare

_STORAGE = {
    "nexus": {"domain": "d", "repository": "r"},
    "s3": {"bucket_name": "b"},
    "azure": {"account_url": "u", "container_name": "c"},
    "oci": {"bucket_name": "b", "namespace_name": "n"},
}


@pytest.fixture
def make_providers_config() -> ProvidersConfig:
    """Provide a ProvidersConfig with ``github`` (ssh) and ``bitbucket`` (basic) providers.

    Replaces: nothing.
    Kind: data.
    Behaviour: storage section filled with minimal valid values.
    Not exercised: nothing hidden (pure pydantic model).
    Scope: function.
    """
    return ProvidersConfig.model_validate(
        {
            "provider": {
                "github": {"auth_type": "ssh", "branches": ["main"]},
                "bitbucket": {"branches": ["master", "dev"]},
            },
            "storage": _STORAGE,
        }
    )


def test_providerconfig_valid_applies_defaults() -> None:
    """kwargs defaults to empty and auth_type to basic."""
    provider = ProviderConfig(branches=["main"])
    assert compare("eq", (provider.kwargs, provider.auth_type), ({}, "basic"))


@pytest.mark.parametrize(
    "data",
    [
        pytest.param({"branches": ["main"], "unknown": 1}, id="extra_field"),
        pytest.param({"branches": ["main"], "auth_type": "token"}, id="bad_auth_type"),
        pytest.param({}, id="missing_branches"),
    ],
)
def test_providerconfig_invalid_rejects_data(data: dict) -> None:
    """Invalid provider data is rejected."""
    with pytest.raises(ValidationError):
        ProviderConfig.model_validate(data)


def test_providersconfig_valid_get_provider_config(make_providers_config: ProvidersConfig) -> None:
    """A configured provider is returned."""
    assert compare("eq", make_providers_config.get_provider_config("github").branches, ["main"])


def test_providersconfig_valid_get_provider_config_unknown(make_providers_config: ProvidersConfig) -> None:
    """An unknown provider yields None."""
    assert compare("is", make_providers_config.get_provider_config("nope"), None)


def test_providersconfig_valid_get_available_providers(make_providers_config: ProvidersConfig) -> None:
    """Provider names are listed in declaration order."""
    assert compare("eq", make_providers_config.get_available_providers(), ["github", "bitbucket"])


def test_providersconfig_valid_get_credentials_storage_uses_nexus(
    mocker, make_providers_config: ProvidersConfig
) -> None:
    """The storage provider resolves to Nexus credentials."""
    mock_add = mocker.patch("git.provider.config.add_credentials", autospec=True)
    make_providers_config.get_credentials("storage")
    mock_add.assert_called_once_with("nexus")


def test_providersconfig_valid_get_credentials_uses_auth_type(
    mocker, make_providers_config: ProvidersConfig
) -> None:
    """A configured provider resolves credentials with its auth_type."""
    mock_add = mocker.patch("git.provider.config.add_credentials", autospec=True)
    make_providers_config.get_credentials("github")
    mock_add.assert_called_once_with("github", auth_type="ssh")


def test_providersconfig_valid_get_credentials_unknown_provider(
    mocker, make_providers_config: ProvidersConfig
) -> None:
    """An unconfigured provider has no credentials."""
    mocker.patch("git.provider.config.add_credentials", autospec=True)
    assert compare("is", make_providers_config.get_credentials("nope"), None)


def test_loaddefaultprovidersconfig_valid_reads_file(tmp_path: Path) -> None:
    """The given JSON file is parsed into a ProvidersConfig."""
    path = tmp_path / "providers.json"
    path.write_text(json.dumps({"provider": {"x": {"branches": ["a"]}}, "storage": _STORAGE}), encoding="utf-8")
    assert compare("eq", load_default_providers_config(path).get_available_providers(), ["x"])


def test_loaddefaultprovidersconfig_valid_defaults_to_packaged_file(monkeypatch, tmp_path: Path) -> None:
    """Without a path the module default path is read."""
    path = tmp_path / "providers.json"
    path.write_text(json.dumps({"provider": {"y": {"branches": ["a"]}}, "storage": _STORAGE}), encoding="utf-8")
    monkeypatch.setattr(config, "DEFAULT_PROVIDERS_CONFIG_PATH", path)
    assert compare("eq", load_default_providers_config().get_available_providers(), ["y"])


def test_loaddefaultprovidersconfig_invalid_bad_content(tmp_path: Path) -> None:
    """Content that does not match the schema is rejected."""
    path = tmp_path / "providers.json"
    path.write_text("{}", encoding="utf-8")
    with pytest.raises(ValidationError):
        load_default_providers_config(path)


def test_defaultprovidersconfig_valid_packaged_config_lists_providers() -> None:
    """The packaged default config declares the three known providers."""
    assert compare("eq", config.DEFAULT_PROVIDERS_CONFIG.get_available_providers(), ["storage", "github", "bitbucket"])


def test_resolvedefaultprovidersconfigpath_valid_finds_dev_layout(monkeypatch, tmp_path: Path) -> None:
    """A conf/ file in a parent directory is found first."""
    expected = tmp_path / "conf" / "default_providers_config.json"
    expected.parent.mkdir()
    expected.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(config, "__file__", str(tmp_path / "a" / "b" / "config.py"))
    assert compare("eq", config._resolve_default_providers_config_path(), expected.resolve())


def test_resolvedefaultprovidersconfigpath_valid_finds_installed_layout(monkeypatch, tmp_path: Path) -> None:
    """An installer/<version>/conf file is found when no dev layout exists."""
    expected = tmp_path / "installer" / "1.0" / "conf" / "default_providers_config.json"
    expected.parent.mkdir(parents=True)
    expected.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(config, "__file__", str(tmp_path / "a" / "config.py"))
    assert compare("eq", config._resolve_default_providers_config_path(), expected.resolve())


def test_resolvedefaultprovidersconfigpath_invalid_not_found(monkeypatch, tmp_path: Path) -> None:
    """FileNotFoundError is raised when no layout contains the file."""
    monkeypatch.setattr(config, "__file__", str(tmp_path / "a" / "config.py"))
    with pytest.raises(FileNotFoundError):
        config._resolve_default_providers_config_path()
