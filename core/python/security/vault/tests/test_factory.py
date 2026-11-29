"""Tests for security.vault.factory."""

import pytest

from security.vault import factory
from utils.utils_for_unit_tests import compare


@pytest.fixture
def mock_factory_method(mocker, mock_vault):
    """Replace the generic class loader used by ``add_vault``.

    Replaces: ``security.vault.factory.factory_method``.
    Kind: mock.
    Behaviour: returns ``mock_vault``.
    Not exercised: dynamic import of the vault class.
    Scope: function.
    """
    mock = mocker.patch("security.vault.factory.factory_method", autospec=True)
    mock.return_value = mock_vault
    return mock


@pytest.fixture
def azure_backend_factory(mocker, mock_add_vault, mock_add_backend):
    """Provide the ``backend_factory`` closure that ``add_azure_vault`` gives to the vault.

    Replaces: ``credentials.azure_credentials.AzureCredentials``, ``backend.factory.add_backend``,
        ``security.vault.factory.add_vault``.
    Kind: mock.
    Behaviour: ``add_azure_vault`` is called once; the closure it passed to ``add_vault`` is returned.
    Not exercised: Azure authentication.
    Scope: function.
    """
    mocker.patch("credentials.azure_credentials.AzureCredentials", autospec=True)
    factory.add_azure_vault()
    return mock_add_vault.call_args.kwargs["backend_factory"]


def test_addvault_valid_returns_loaded_vault(mock_factory_method, mock_vault) -> None:
    assert compare("is", factory.add_vault("s3", backend=1), mock_vault)


def test_addvault_valid_loads_vault_from_vault_package(mock_factory_method) -> None:
    factory.add_vault("s3", backend=1)

    mock_factory_method.assert_called_once_with("s3", "security.vault", backend=1)


def test_adds3vault_valid_returns_s3_vault(mocker, mock_add_backend, mock_add_vault, mock_vault) -> None:
    mocker.patch("credentials.s3_credentials.S3Credentials", autospec=True)

    assert compare("is", factory.add_s3_vault(), mock_vault)


@pytest.mark.parametrize(
    ("region", "expected_kwargs"),
    [
        pytest.param("eu-west-3", {"AWS_DEFAULT_REGION": "eu-west-3"}, id="region"),
        pytest.param(None, {}, id="default-region"),
    ],
)
def test_adds3vault_valid_builds_credentials_from_region(
    mocker, mock_add_backend, mock_add_vault, region: str | None, expected_kwargs: dict
) -> None:
    mock_credentials = mocker.patch("credentials.s3_credentials.S3Credentials", autospec=True)

    factory.add_s3_vault(region_name=region)

    mock_credentials.assert_called_once_with(**expected_kwargs)


def test_adds3vault_valid_builds_s3_vault_backend(mocker, mock_add_backend, mock_add_vault) -> None:
    mock_credentials = mocker.patch("credentials.s3_credentials.S3Credentials", autospec=True)

    factory.add_s3_vault()

    mock_add_backend.assert_called_once_with(name="s3_vault", credentials=mock_credentials.return_value)


def test_adds3vault_valid_wires_backend_into_vault(mocker, mock_add_backend, mock_add_vault) -> None:
    mocker.patch("credentials.s3_credentials.S3Credentials", autospec=True)

    factory.add_s3_vault()

    mock_add_vault.assert_called_once_with(name="s3", backend=mock_add_backend.return_value)


def test_addazurevault_valid_returns_azure_vault(mocker, mock_add_vault, mock_vault) -> None:
    mocker.patch("credentials.azure_credentials.AzureCredentials", autospec=True)

    assert compare("is", factory.add_azure_vault(), mock_vault)


def test_addazurevault_valid_backend_factory_builds_one_backend_per_key_vault(
    mocker, azure_backend_factory, mock_add_backend
) -> None:
    azure_backend_factory("vault-x")

    mock_add_backend.assert_called_once_with(
        name="azure_vault", credentials=mocker.ANY, vault_name="vault-x"
    )


def test_addazurevault_valid_backend_factory_returns_the_backend(azure_backend_factory, mock_add_backend) -> None:
    assert compare("is", azure_backend_factory("vault-x"), mock_add_backend.return_value)


@pytest.mark.parametrize(
    "resolver",
    [pytest.param(None, id="no-resolver"), pytest.param(str, id="resolver")],
)
def test_addocivault_valid_wires_backend_and_resolver(mock_add_backend, mock_add_vault, resolver) -> None:
    factory.add_oci_vault(resolve_secret_id=resolver)

    mock_add_vault.assert_called_once_with(
        name="oci", backend=mock_add_backend.return_value, resolve_secret_id=resolver
    )


def test_addocivault_valid_builds_oci_backend(mock_add_backend, mock_add_vault) -> None:
    factory.add_oci_vault()

    mock_add_backend.assert_called_once_with(name="oci_vault")


def test_addocivault_valid_returns_oci_vault(mock_add_backend, mock_add_vault, mock_vault) -> None:
    assert compare("is", factory.add_oci_vault(), mock_vault)


def test_addhashicorpvault_valid_wires_backend_into_vault(mocker, mock_add_backend, mock_add_vault) -> None:
    mocker.patch("credentials.hashicorp_credentials.HashicorpCredentials", autospec=True)

    factory.add_hashicorp_vault()

    mock_add_vault.assert_called_once_with(name="hashicorp", backend=mock_add_backend.return_value)


def test_addhashicorpvault_valid_builds_backend_from_environment_credentials(
    mocker, mock_add_backend, mock_add_vault
) -> None:
    mock_credentials = mocker.patch("credentials.hashicorp_credentials.HashicorpCredentials", autospec=True)

    factory.add_hashicorp_vault()

    mock_add_backend.assert_called_once_with(name="hashicorp_vault", credentials=mock_credentials.return_value)


def test_addhashicorpvault_valid_returns_hashicorp_vault(mocker, mock_add_backend, mock_add_vault, mock_vault) -> None:
    mocker.patch("credentials.hashicorp_credentials.HashicorpCredentials", autospec=True)

    assert compare("is", factory.add_hashicorp_vault(), mock_vault)


def test_addhashicorpvault_invalid_propagates_missing_environment_error(mocker, mock_add_backend) -> None:
    mocker.patch(
        "credentials.hashicorp_credentials.HashicorpCredentials",
        autospec=True,
        side_effect=RuntimeError("VAULT_ADDR is not set"),
    )

    with pytest.raises(RuntimeError, match="VAULT_ADDR"):
        factory.add_hashicorp_vault()


def test_addsecretvault_valid_wraps_builtin_vault(mocker, mock_add_vault, mock_vault) -> None:
    mock_builtin = mocker.patch("security.vault.factory.add_builtin_vault", autospec=True)

    factory.add_secret_vault("s3", region_name="eu-west-3")

    mock_add_vault.assert_called_once_with(name="secret", vault=mock_builtin.return_value)


def test_addsecretvault_valid_forwards_arguments_to_builtin_helper(mocker, mock_add_vault) -> None:
    mock_builtin = mocker.patch("security.vault.factory.add_builtin_vault", autospec=True)

    factory.add_secret_vault("s3", region_name="eu-west-3")

    mock_builtin.assert_called_once_with("s3", region_name="eu-west-3")


def test_addsecretvault_valid_returns_secret_vault(mocker, mock_add_vault, mock_vault) -> None:
    mocker.patch("security.vault.factory.add_builtin_vault", autospec=True)

    assert compare("is", factory.add_secret_vault("s3"), mock_vault)


@pytest.fixture
def mock_factory_function(mocker):
    """Replace the attribute loader used by ``add_builtin_vault``.

    Replaces: ``security.vault.factory.factory_function``.
    Kind: mock.
    Behaviour: returns a builder mock whose result is the string ``"built"``.
    Not exercised: module attribute lookup.
    Scope: function.
    """
    mock = mocker.patch("security.vault.factory.factory_function", autospec=True)
    mock.return_value = mocker.create_autospec(lambda **kwargs: None, return_value="built")
    return mock


def test_addbuiltinvault_valid_returns_builder_result(mock_factory_function) -> None:
    assert compare("eq", factory.add_builtin_vault("s3"), "built")


def test_addbuiltinvault_valid_looks_up_the_helper_named_after_the_vault(mock_factory_function) -> None:
    factory.add_builtin_vault("s3")

    mock_factory_function.assert_called_once_with(module_name=factory.__name__, attribute_name="add_s3_vault")


def test_addbuiltinvault_valid_forwards_arguments_to_the_helper(mock_factory_function) -> None:
    factory.add_builtin_vault("s3", region_name="eu-west-3")

    mock_factory_function.return_value.assert_called_once_with(region_name="eu-west-3")


def test_addbuiltinvault_invalid_unknown_helper_raises_attribute_error(mocker) -> None:
    mocker.patch("security.vault.factory.factory_function", autospec=True, side_effect=AttributeError)

    with pytest.raises(AttributeError):
        factory.add_builtin_vault("unknown")
