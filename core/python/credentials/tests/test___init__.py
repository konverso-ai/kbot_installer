"""Tests for the credentials package ``__init__``."""

import credentials
from credentials.factory import add_credentials
from utils.utils_for_unit_tests import compare


def test_init_valid_exports_all_names() -> None:
    """Test the package exports its public names."""
    assert compare(
        "eq",
        sorted(credentials.__all__),
        ["ClientSecretCredentialsBase", "CredentialsBase", "StorageCredentialsBase", "add_credentials"],
    )


def test_init_valid_reexports_add_credentials() -> None:
    """Test add_credentials is the factory function."""
    assert compare("is", credentials.add_credentials, add_credentials)
