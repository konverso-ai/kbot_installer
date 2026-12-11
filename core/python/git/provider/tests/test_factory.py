"""Tests for the factory module."""

from unittest.mock import create_autospec

import pytest

from git.provider.config import ProviderConfig
from git.provider.errors import ProviderError
from git.provider.factory import (
    _build_provider,
    _has_credentials,
    _resolve_auth,
    add_provider,
    add_selector_provider,
    add_storage_provider,
    add_transport_provider,
    build_configured_storage,
    build_storage_provider,
)
from git.provider.storage_provider import StorageProvider
from storage.base import StorageBackendEnum
from utils.utils_for_unit_tests import compare

# (builder name, credentials class, auth attribute of mock_provider_builders, auth name, provider, account)
_BUILDERS = [
    pytest.param("ssh_github_provider", "SshGithubCredentials", "ssh_auth", "ssh", "github", "konverso-ai", id="ssh_github"),
    pytest.param("ssh_bitbucket_provider", "SshBitbucketCredentials", "ssh_auth", "ssh", "bitbucket", "konversoai", id="ssh_bitbucket"),
    pytest.param("basic_github_provider", "BasicGithubCredentials", "http_auth", "basic", "github", "konverso-ai", id="basic_github"),
    pytest.param("basic_bitbucket_provider", "BasicBitbucketCredentials", "http_auth", "basic", "bitbucket", "konversoai", id="basic_bitbucket"),
]


def test_addprovider_valid_returns_constructed_provider(mock_factory_method) -> None:
    """The provider built by the generic factory is returned."""
    assert compare("is", add_provider("storage"), mock_factory_method.return_value)


def test_addprovider_valid_forwards_name_and_kwargs(mock_factory_method) -> None:
    """The name, package and keyword arguments reach the generic factory."""
    add_provider("github", account_name="acme")
    mock_factory_method.assert_called_once_with("github", "git.provider", account_name="acme")


@pytest.mark.parametrize("error", [ImportError, AttributeError, TypeError])
def test_addprovider_invalid_factory_errors_propagate(mock_factory_method, error: type[Exception]) -> None:
    """Import, attribute and type errors are not swallowed."""
    mock_factory_method.side_effect = error("boom")
    with pytest.raises(error):
        add_provider("nope")


@pytest.mark.parametrize(("builder", "credentials", "auth", "auth_name", "provider", "account"), _BUILDERS)
def test_providerbuilders_valid_build_auth_from_credentials(
    mock_provider_builders, builder: str, credentials: str, auth: str, auth_name: str, provider: str, account: str
) -> None:
    """Each builder creates its auth from the credentials' auth kwargs."""
    import git.provider.factory as factory

    getattr(factory, builder)()
    getattr(mock_provider_builders, auth).assert_called_once_with(name=auth_name, key="value")


@pytest.mark.parametrize(("builder", "credentials", "auth", "auth_name", "provider", "account"), _BUILDERS)
def test_providerbuilders_valid_build_dulwich_versioner_with_auth(
    mock_provider_builders, builder: str, credentials: str, auth: str, auth_name: str, provider: str, account: str
) -> None:
    """Each builder gives its auth to a dulwich versioner."""
    import git.provider.factory as factory

    getattr(factory, builder)()
    mock_provider_builders.versioner.assert_called_once_with("dulwich", auth=getattr(mock_provider_builders, auth).return_value)


@pytest.mark.parametrize(("builder", "credentials", "auth", "auth_name", "provider", "account"), _BUILDERS)
def test_providerbuilders_valid_create_provider(
    mock_provider_builders, builder: str, credentials: str, auth: str, auth_name: str, provider: str, account: str
) -> None:
    """Each builder creates its provider with account and versioner."""
    import git.provider.factory as factory

    getattr(factory, builder)()
    mock_provider_builders.factory_method.assert_called_once_with(
        provider, "git.provider", account_name=account, versioner=mock_provider_builders.versioner.return_value
    )


def test_addtransportprovider_valid_builds_with_matching_function(mocker) -> None:
    """The ``{transport}_{provider}_provider`` function of the module is used."""
    mock_factory_function = mocker.patch("git.provider.factory.factory_function", autospec=True)
    add_transport_provider("ssh", "github")
    mock_factory_function.assert_called_once_with(module_name="git.provider.factory", attribute_name="ssh_github_provider")


def test_addtransportprovider_valid_returns_builder_result(mocker) -> None:
    """The result of the matching builder is returned."""
    mock_factory_function = mocker.patch("git.provider.factory.factory_function", autospec=True)
    assert compare("is", add_transport_provider("ssh", "github"), mock_factory_function.return_value.return_value)


def test_addtransportprovider_invalid_unknown_builder(mocker) -> None:
    """A missing builder function raises AttributeError."""
    mocker.patch("git.provider.factory.factory_function", autospec=True, side_effect=AttributeError("none"))
    with pytest.raises(AttributeError):
        add_transport_provider("ssh", "nope")


def test_addstorageprovider_valid_builds_backend_from_kwargs(mocker, mock_factory_method) -> None:
    """The storage backend is built from the explicit kwargs."""
    mock_storage = mocker.patch("git.provider.factory.add_builtin_storage", autospec=True)
    add_storage_provider("s3", bucket_name="b")
    mock_storage.assert_called_once_with(name="s3", bucket_name="b")


def test_addstorageprovider_valid_wraps_storage_in_provider(mocker, mock_factory_method) -> None:
    """The built storage is wrapped in a storage provider."""
    mock_storage = mocker.patch("git.provider.factory.add_builtin_storage", autospec=True)
    add_storage_provider("s3")
    mock_factory_method.assert_called_once_with("storage", "git.provider", storage=mock_storage.return_value)


def test_buildconfiguredstorage_valid_nexus_resolves_auth(mocker, mock_config) -> None:
    """Nexus storage is built with the resolved storage auth."""
    mock_resolve = mocker.patch("git.provider.factory._resolve_auth", autospec=True)
    mock_from_config = mocker.patch("git.provider.factory.add_storage_from_config", autospec=True)
    build_configured_storage("nexus", "bundles", mock_config)
    mock_from_config.assert_called_once_with(mock_config.storage, "nexus", "bundles", mock_resolve.return_value)


def test_buildconfiguredstorage_valid_other_backend_has_no_auth(mocker, mock_config) -> None:
    """Non-nexus backends are built without auth."""
    mocker.patch("git.provider.factory._resolve_auth", autospec=True)
    mock_from_config = mocker.patch("git.provider.factory.add_storage_from_config", autospec=True)
    build_configured_storage("s3", None, mock_config)
    mock_from_config.assert_called_once_with(mock_config.storage, "s3", None, None)


def test_buildconfiguredstorage_valid_returns_built_storage(mocker, mock_config) -> None:
    """The built storage is returned unwrapped."""
    mocker.patch("git.provider.factory._resolve_auth", autospec=True)
    mock_from_config = mocker.patch("git.provider.factory.add_storage_from_config", autospec=True)
    assert compare("is", build_configured_storage("s3", None, mock_config), mock_from_config.return_value)


def test_hascredentials_valid_complete_credentials(mock_config, mock_credentials, mock_factory_log) -> None:
    """Credentials without missing variables are usable."""
    mock_config.get_credentials.return_value = mock_credentials
    assert compare("eq", _has_credentials("github", mock_config), True)


def test_hascredentials_valid_missing_env_vars(mock_config, mock_credentials, mock_factory_log) -> None:
    """Missing variables make the credentials unusable."""
    mock_credentials.missing_env_vars.return_value = ["TOKEN"]
    mock_config.get_credentials.return_value = mock_credentials
    assert compare("eq", _has_credentials("github", mock_config), False)


def test_hascredentials_valid_unknown_provider(mock_config, mock_factory_log) -> None:
    """A provider without credentials definition has no credentials."""
    mock_config.get_credentials.return_value = None
    assert compare("eq", _has_credentials("nope", mock_config), False)


def test_resolveauth_valid_builds_auth_from_credentials(mocker, mock_config, mock_credentials, mock_factory_log) -> None:
    """The auth is built from the provider's auth type and credentials."""
    mock_add_auth = mocker.patch("git.provider.factory.add_auth", autospec=True)
    mock_config.get_credentials.return_value = mock_credentials
    mock_config.get_provider_config.return_value = ProviderConfig(auth_type="ssh", branches=[])
    _resolve_auth("github", mock_config)
    mock_add_auth.assert_called_once_with("ssh", key="value")


def test_resolveauth_valid_returns_auth(mocker, mock_config, mock_credentials, mock_factory_log) -> None:
    """The built auth is returned."""
    mock_add_auth = mocker.patch("git.provider.factory.add_auth", autospec=True)
    mock_config.get_credentials.return_value = mock_credentials
    mock_config.get_provider_config.return_value = ProviderConfig(auth_type="ssh", branches=[])
    assert compare("is", _resolve_auth("github", mock_config), mock_add_auth.return_value)


@pytest.mark.parametrize(
    "case",
    ["unknown_credentials", "missing_env_vars", "no_provider_config", "no_auth_kwargs", "import_error", "generic_error"],
)
def test_resolveauth_valid_returns_none_when_unavailable(
    mocker, mock_config, mock_credentials, mock_factory_log, case: str
) -> None:
    """Any missing piece or failing auth creation yields None."""
    mock_add_auth = mocker.patch("git.provider.factory.add_auth", autospec=True)
    mock_config.get_credentials.return_value = None if case == "unknown_credentials" else mock_credentials
    mock_config.get_provider_config.return_value = None if case == "no_provider_config" else ProviderConfig(branches=[])
    mock_credentials.missing_env_vars.return_value = ["X"] if case == "missing_env_vars" else []
    mock_credentials.auth_kwargs.return_value = {} if case == "no_auth_kwargs" else {"key": "value"}
    mock_add_auth.side_effect = {"import_error": ImportError("x"), "generic_error": RuntimeError("x")}.get(case)
    assert compare("is", _resolve_auth("github", mock_config), None)


def _config(mock_config, name: str = "github"):
    mock_config.get_provider_config.return_value = ProviderConfig(
        kwargs={"account_name": "acme"}, branches=["main"], auth_type="basic"
    )
    return mock_config


def test_buildprovider_valid_unconfigured_provider_is_none(mock_config, mock_build_deps, mock_factory_log) -> None:
    """A provider without configuration is skipped."""
    mock_config.get_provider_config.return_value = None
    assert compare("is", _build_provider("github", mock_config), None)


def test_buildprovider_valid_missing_credentials_is_none(mock_config, mock_build_deps, mock_factory_log) -> None:
    """A provider that needs credentials and has none is skipped."""
    mock_build_deps.has_credentials.return_value = False
    assert compare("is", _build_provider("storage", _config(mock_config), ), None)


def test_buildprovider_valid_git_provider_gets_versioner_with_auth(mock_config, mock_build_deps, mock_factory_log) -> None:
    """Git providers receive a dulwich versioner built with the resolved auth."""
    _build_provider("github", _config(mock_config))
    mock_build_deps.add_versioner.assert_called_once_with("dulwich", auth=mock_build_deps._resolve_auth.return_value)


def test_buildprovider_valid_git_provider_allows_anonymous_access(mock_config, mock_build_deps, mock_factory_log) -> None:
    """Credentials are not required for github and bitbucket."""
    mock_build_deps.has_credentials.return_value = False
    _build_provider("github", _config(mock_config))
    mock_build_deps.add_provider.assert_called_once_with(
        name="github", account_name="acme", versioner=mock_build_deps.add_versioner.return_value
    )


def test_buildprovider_valid_nexus_storage_uses_configured_storage(mock_config, mock_build_deps, mock_factory_log) -> None:
    """The nexus storage provider is built from config and resolved auth."""
    _build_provider("storage", _config(mock_config))
    mock_build_deps.add_storage_from_config.assert_called_once_with(
        mock_config.storage, "nexus", auth=mock_build_deps._resolve_auth.return_value
    )


def test_buildprovider_valid_nexus_storage_provider_arguments(mock_config, mock_build_deps, mock_factory_log) -> None:
    """The nexus storage provider receives its storage and fallback branches."""
    _build_provider("storage", _config(mock_config))
    mock_build_deps.add_provider.assert_called_once_with(
        name="storage",
        account_name="acme",
        storage=mock_build_deps.add_storage_from_config.return_value,
        branches=["main"],
    )


def test_buildprovider_valid_cloud_storage_reads_artifacts_area(mock_config, mock_build_deps, mock_factory_log) -> None:
    """Cloud backends are built for the artifacts area without credentials checks."""
    mock_build_deps.has_credentials.return_value = False
    _build_provider("storage", _config(mock_config), storage_backend=StorageBackendEnum.AZURE)
    mock_build_deps.build_configured_storage.assert_called_once_with("azure", area="artifacts", config=mock_config)


def test_buildprovider_valid_cloud_storage_provider_arguments(mock_config, mock_build_deps, mock_factory_log) -> None:
    """Cloud storage providers receive their storage and fallback branches."""
    _build_provider("storage", _config(mock_config), storage_backend=StorageBackendEnum.S3)
    mock_build_deps.add_provider.assert_called_once_with(
        name="storage",
        account_name="acme",
        storage=mock_build_deps.build_configured_storage.return_value,
        branches=["main"],
    )


def test_buildprovider_valid_returns_built_provider(mock_config, mock_build_deps, mock_factory_log) -> None:
    """The provider created by add_provider is returned."""
    assert compare("is", _build_provider("github", _config(mock_config)), mock_build_deps.add_provider.return_value)


@pytest.mark.parametrize("error", [ProviderError("x"), RuntimeError("x")], ids=["provider_error", "generic_error"])
def test_buildprovider_valid_creation_failure_is_none(mock_config, mock_build_deps, mock_factory_log, error: Exception) -> None:
    """Creation failures other than invalid configuration yield None."""
    mock_build_deps.add_provider.side_effect = error
    assert compare("is", _build_provider("github", _config(mock_config)), None)


def test_buildprovider_invalid_configuration_raises_provider_error(mock_config, mock_build_deps, mock_factory_log) -> None:
    """An invalid configuration is reported as ProviderError."""
    mock_build_deps.add_provider.side_effect = ValueError("bad config")
    with pytest.raises(ProviderError, match="Failed to configure provider 'github': bad config"):
        _build_provider("github", _config(mock_config))


def test_buildstorageprovider_valid_returns_storage_provider(mocker, mock_config) -> None:
    """A built storage provider is returned."""
    provider = create_autospec(StorageProvider, spec_set=True, instance=True)
    mocker.patch("git.provider.factory._build_provider", autospec=True, return_value=provider)
    assert compare("is", build_storage_provider(StorageBackendEnum.S3, mock_config), provider)


def test_buildstorageprovider_valid_forwards_backend(mocker, mock_config) -> None:
    """The storage provider is requested for the given backend."""
    mock_build = mocker.patch(
        "git.provider.factory._build_provider",
        autospec=True,
        return_value=create_autospec(StorageProvider, spec_set=True, instance=True),
    )
    build_storage_provider(StorageBackendEnum.S3, mock_config)
    mock_build.assert_called_once_with("storage", mock_config, storage_backend=StorageBackendEnum.S3)


def test_buildstorageprovider_invalid_not_configured(mocker, mock_config) -> None:
    """A missing storage provider raises ProviderError."""
    mocker.patch("git.provider.factory._build_provider", autospec=True, return_value=None)
    with pytest.raises(ProviderError, match="Storage provider 'azure' is not configured"):
        build_storage_provider(StorageBackendEnum.AZURE, mock_config)


def test_addselectorprovider_valid_skips_unbuildable_providers(mock_config, mock_selector_deps) -> None:
    """Only providers that could be built are selectable."""
    add_selector_provider(["storage", "none", "github"], mock_config, quiet=True)
    mock_selector_deps.add_provider.assert_called_once_with(
        name="selector", providers=["provider-storage", "provider-github"], quiet=True
    )


def test_addselectorprovider_valid_returns_selector(mock_config, mock_selector_deps) -> None:
    """The selector built by add_provider is returned."""
    assert compare("is", add_selector_provider(["github"], mock_config), mock_selector_deps.add_provider.return_value)


def test_addselectorprovider_valid_forwards_quiet_and_backend(mock_config, mock_selector_deps) -> None:
    """quiet and storage_backend reach every provider build."""
    add_selector_provider(["storage"], mock_config, quiet=True, storage_backend=StorageBackendEnum.OCI)
    mock_selector_deps.build.assert_called_once_with("storage", mock_config, quiet=True, storage_backend=StorageBackendEnum.OCI)


def test_addselectorprovider_invalid_no_provider_built(mock_config, mock_selector_deps) -> None:
    """ProviderError is raised when nothing could be built."""
    with pytest.raises(ProviderError, match="No provider could be built from"):
        add_selector_provider(["none"], mock_config)
