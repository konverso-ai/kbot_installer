"""Shared fixtures for the ``git.provider`` unit tests."""

from types import SimpleNamespace
from unittest.mock import NonCallableMagicMock, create_autospec

import pytest

from credentials.base import AuthCredentialsBase
from git.provider.base import ProviderBase
from git.provider.config import ProvidersConfig
from git.provider.utils import FileInfo
from git.versioner import VersionerBase
from storage.base import StorageBase


# --- provider_mixin / bitbucket_provider / github_provider ---
@pytest.fixture
def mock_versioner() -> VersionerBase:
    """Provide a strict mock of the git versioner used by plain-git providers.

    Replaces: nothing (autospec instance of ``git.versioner.VersionerBase``).
    Kind: mock.
    Behaviour: every method returns an autospec default; ``_get_auth`` returns
        ``None`` so HTTPS URLs are built.
    Not exercised: real clone, checkout and remote lookups.
    Scope: function (calls are asserted per test).
    """
    versioner = create_autospec(VersionerBase, spec_set=True, instance=True)
    versioner._get_auth.return_value = None
    return versioner


# --- branch_resolver / selector_provider ---
@pytest.fixture
def mock_provider() -> ProviderBase:
    """Provide a strict mock of a repository provider.

    Replaces: nothing (autospec instance of ``git.provider.base.ProviderBase``).
    Kind: mock.
    Behaviour: ``clone_and_checkout`` succeeds, ``remote_exists`` returns a
        mock value, ``get_name`` returns a mock value.
    Not exercised: real cloning of any provider.
    Scope: function (calls are asserted per test).
    """
    return create_autospec(ProviderBase, spec_set=True, instance=True)


# --- utils ---
@pytest.fixture
def make_file_info() -> FileInfo:
    """Provide a FileInfo built from fixed values.

    Replaces: nothing.
    Kind: data.
    Behaviour: product ``test_product`` on host ``nexus.example.com``, repository ``raw``, branch ``master``.
    Not exercised: nothing hidden (pure dataclass).
    Scope: function.
    """
    return FileInfo(name="test_product", host="nexus.example.com", repository="raw", branch="master")


# --- selector_provider ---
@pytest.fixture
def mock_clone_with_branch_fallback(mocker):
    """Provide a strict mock of the branch-fallback clone used by the selector.

    Replaces: git.provider.selector_provider.clone_with_branch_fallback.
    Kind: mock.
    Behaviour: returns ``"main"`` (the branch used).
    Not exercised: real branch fallback and provider cloning.
    Scope: function (calls are asserted per test).
    """
    mock = mocker.patch("git.provider.selector_provider.clone_with_branch_fallback", autospec=True)
    mock.return_value = "main"
    return mock


@pytest.fixture
def mock_get_branches_to_try(mocker):
    """Provide a strict mock of the branch-ordering helper used by the selector.

    Replaces: git.provider.selector_provider.get_branches_to_try.
    Kind: stub.
    Behaviour: returns ``["main"]``.
    Not exercised: real branch ordering and de-duplication.
    Scope: function.
    """
    mock = mocker.patch("git.provider.selector_provider.get_branches_to_try", autospec=True)
    mock.return_value = ["main"]
    return mock


@pytest.fixture
def mock_selector_log(mocker):
    """Provide a mock of the selector module logger.

    Replaces: git.provider.selector_provider.log.
    Kind: mock.
    Behaviour: records log calls, emits nothing.
    Not exercised: real log output.
    Scope: function.
    """
    return mocker.patch("git.provider.selector_provider.log", autospec=True)


# --- storage_provider ---
@pytest.fixture
def mock_storage():
    """Provide a strict mock of the object storage backend (no ``exists`` method).

    Replaces: nothing (autospec instance of ``storage.base.StorageBase``).
    Kind: mock.
    Behaviour: every method returns an autospec default.
    Not exercised: real downloads and reads.
    Scope: function (calls are asserted per test).
    """
    return create_autospec(StorageBase, spec_set=True, instance=True)


@pytest.fixture
def make_exists_storage():
    """Provide a factory of storage fakes exposing an ``exists`` method.

    Replaces: nothing.
    Kind: fake.
    Behaviour: ``make_exists_storage(outcome)`` returns an object whose ``exists(key)``
        records the key in ``calls`` then returns ``outcome``, or raises it when it is an exception.
    Not exercised: real object lookup.
    Scope: function.
    """

    class _ExistsStorage:
        def __init__(self, outcome: object) -> None:
            self.outcome = outcome
            self.calls: list[str] = []

        def exists(self, key: str) -> object:
            self.calls.append(key)
            if isinstance(self.outcome, Exception):
                raise self.outcome
            return self.outcome

    return _ExistsStorage


@pytest.fixture
def mock_build_object_key(mocker):
    """Provide a stub of the object-key builder used by the storage provider.

    Replaces: git.provider.storage_provider.build_object_key.
    Kind: mock.
    Behaviour: returns ``"object/key"``.
    Not exercised: real key formatting.
    Scope: function.
    """
    mock = mocker.patch("git.provider.storage_provider.build_object_key", autospec=True)
    mock.return_value = "object/key"
    return mock


@pytest.fixture
def mock_build_latest_description_key(mocker):
    """Provide a stub of the description-key builder used by the storage provider.

    Replaces: git.provider.storage_provider.build_latest_description_key.
    Kind: mock.
    Behaviour: returns ``"description/key"``.
    Not exercised: real key formatting.
    Scope: function.
    """
    mock = mocker.patch("git.provider.storage_provider.build_latest_description_key", autospec=True)
    mock.return_value = "description/key"
    return mock


@pytest.fixture
def mock_product(mocker):
    """Provide a strict mock of the ``Product`` model used to parse descriptions.

    Replaces: git.provider.storage_provider.Product.
    Kind: mock.
    Behaviour: ``Product.from_json`` returns a mock whose ``build`` is a mock value.
    Not exercised: real JSON parsing and validation.
    Scope: function.
    """
    return mocker.patch("git.provider.storage_provider.Product", autospec=True)


@pytest.fixture
def mock_storage_log(mocker):
    """Provide a mock of the storage provider logger.

    Replaces: git.provider.storage_provider.log.
    Kind: mock.
    Behaviour: records log calls, emits nothing.
    Not exercised: real log output.
    Scope: function.
    """
    return mocker.patch("git.provider.storage_provider.log", autospec=True)


# --- factory ---
@pytest.fixture
def mock_factory_method(mocker):
    """Provide a mock of the generic provider constructor used by ``add_provider``.

    Replaces: git.provider.factory.factory_method.
    Kind: mock.
    Behaviour: returns a ``ProviderBase`` autospec instance.
    Not exercised: dynamic import and construction of real providers.
    Scope: function.
    """
    mock = mocker.patch("git.provider.factory.factory_method", autospec=True)
    mock.return_value = create_autospec(ProviderBase, spec_set=True, instance=True)
    return mock


@pytest.fixture
def mock_factory_log(mocker):
    """Provide a mock of the factory module logger.

    Replaces: git.provider.factory.log.
    Kind: mock.
    Behaviour: records log calls, emits nothing.
    Not exercised: real log output.
    Scope: function.
    """
    return mocker.patch("git.provider.factory.log", autospec=True)


@pytest.fixture
def mock_config() -> NonCallableMagicMock:
    """Provide a duck-typed providers configuration.

    Replaces: nothing (``NonCallableMagicMock`` limited to ``get_credentials``,
        ``get_provider_config`` and ``storage``).
    Kind: stub.
    Behaviour: ``get_credentials`` and ``get_provider_config`` return mock values.
    Not exercised: real pydantic validation and environment lookups.
    Scope: function.
    """
    return NonCallableMagicMock(spec_set=["get_credentials", "get_provider_config", "storage"])


@pytest.fixture
def mock_credentials():
    """Provide a strict mock of auth credentials.

    Replaces: nothing (autospec instance of ``credentials.base.AuthCredentialsBase``).
    Kind: stub.
    Behaviour: no missing env vars; ``auth_kwargs`` returns ``{"key": "value"}``.
    Not exercised: real environment variable reads.
    Scope: function.
    """
    credentials = create_autospec(AuthCredentialsBase, spec_set=True, instance=True)
    credentials.missing_env_vars.return_value = []
    credentials.auth_kwargs.return_value = {"key": "value"}
    return credentials


@pytest.fixture
def mock_provider_builders(mocker, mock_factory_method) -> SimpleNamespace:
    """Provide mocks of everything the ``{transport}_{provider}_provider`` builders use.

    Replaces: git.provider.factory.add_ssh_auth, add_http_auth, add_versioner and the four
        ``*Credentials`` classes.
    Kind: mock.
    Behaviour: credentials return ``{"key": "value"}`` as auth kwargs; auth and versioner
        builders return mock values. Attributes: ``ssh_auth``, ``http_auth``, ``versioner``,
        ``credentials`` (class name -> class mock), ``factory_method``.
    Not exercised: real credentials, authentication and dulwich versioners.
    Scope: function.
    """
    credentials = {}
    for name in ("SshGithubCredentials", "SshBitbucketCredentials", "BasicGithubCredentials", "BasicBitbucketCredentials"):
        credentials[name] = mocker.patch(f"git.provider.factory.{name}", autospec=True)
        credentials[name].return_value.auth_kwargs.return_value = {"key": "value"}
    return SimpleNamespace(
        ssh_auth=mocker.patch("git.provider.factory.add_ssh_auth", autospec=True),
        http_auth=mocker.patch("git.provider.factory.add_http_auth", autospec=True),
        versioner=mocker.patch("git.provider.factory.add_versioner", autospec=True),
        credentials=credentials,
        factory_method=mock_factory_method,
    )


@pytest.fixture
def mock_build_deps(mocker):
    """Provide mocks of the collaborators used by ``_build_provider``.

    Replaces: git.provider.factory.add_provider, _resolve_auth, _has_credentials,
        build_configured_storage, add_storage_from_config, add_versioner.
    Kind: mock.
    Behaviour: credentials are available; every builder returns a mock value.
        Attributes of the returned namespace carry the mocked function names.
    Not exercised: real storage, versioner, auth and provider construction.
    Scope: function.
    """
    names = ("add_provider", "_resolve_auth", "_has_credentials", "build_configured_storage", "add_storage_from_config", "add_versioner")
    deps = SimpleNamespace(**{n: mocker.patch(f"git.provider.factory.{n}", autospec=True) for n in names})
    deps.has_credentials = deps._has_credentials
    deps.has_credentials.return_value = True
    return deps


@pytest.fixture
def mock_selector_deps(mocker):
    """Provide mocks of the collaborators used by ``add_selector_provider``.

    Replaces: git.provider.factory._build_provider, git.provider.factory.add_provider.
    Kind: mock.
    Behaviour: ``_build_provider`` returns its call number as a string (``"p0"``, ``"p1"``...)
        unless a name is ``"none"`` (returns None); ``add_provider`` returns a mock value.
    Not exercised: real provider construction.
    Scope: function.
    """
    def build(name, config, **kwargs):
        return None if name == "none" else f"provider-{name}"

    return SimpleNamespace(
        build=mocker.patch("git.provider.factory._build_provider", autospec=True, side_effect=build),
        add_provider=mocker.patch("git.provider.factory.add_provider", autospec=True),
    )


# --- config ---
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
            "storage": {"nexus": {"domain": "d", "repository": "r"}, "s3": {"bucket_name": "b"}, "azure": {"account_url": "u", "container_name": "c"}, "oci": {"bucket_name": "b", "namespace_name": "n"}},
        }
    )
