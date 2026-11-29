"""Tests for git.models module."""

import json
from unittest.mock import NonCallableMagicMock, create_autospec

import pytest

from git.models import GitProtocol, GitProvider, GitRepo, RepoType, _settings_json
from utils.product import Product
from utils.utils_for_unit_tests import compare


@pytest.fixture
def mock_product() -> Product:
    """Provide a strict mock of a Product serializing to fixed strings.

    Replaces: utils.product.Product (instance, spec_set).
    Kind: mock.
    Behaviour: ``to_toml()`` returns "toml", ``to_xml()`` returns "xml".
    Not exercised: real product serialization.
    Scope: function (mutable call records).
    """
    product = create_autospec(Product, spec_set=True, instance=True)
    product.to_toml.return_value = "toml"
    product.to_xml.return_value = "xml"
    return product


def _settings(json_value: str | dict) -> NonCallableMagicMock:
    settings = NonCallableMagicMock(spec_set=["to_conf", "to_json"])
    settings.to_conf.return_value = "conf"
    settings.to_json.return_value = json_value
    return settings


def _repo(product: Product, settings: NonCallableMagicMock) -> GitRepo:
    return GitRepo(
        name="jira",
        protocol=GitProtocol.HTTPS,
        provider=GitProvider.GITHUB,
        type=RepoType.SITE,
        product=product,
        settings=settings,
    )


def test_gitrepo_valid_export_maps_files_to_contents(mock_product: Product) -> None:
    repo = _repo(mock_product, _settings("{}"))

    assert compare(
        "eq",
        repo.export(),
        {
            "pyproject.toml": "toml",
            "description.xml": "xml",
            "conf/kbot.conf": "conf",
            "conf/kbot.json": "{}",
        },
    )


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        pytest.param('{"a": 1}', '{"a": 1}', id="string-kept"),
        pytest.param({"a": 1}, json.dumps({"a": 1}), id="dict-dumped"),
    ],
)
def test_settingsjson_valid_serializes_to_string(value: str | dict, expected: str) -> None:
    assert compare("eq", _settings_json(_settings(value)), expected)


@pytest.mark.parametrize(
    ("enum_member", "expected"),
    [
        (GitProtocol.HTTPS, "https"),
        (GitProtocol.SSH, "ssh"),
        (GitProvider.GITHUB, "github"),
        (GitProvider.BITBUCKET, "bitbucket"),
        (GitProvider.STORAGE, "storage"),
        (RepoType.SITE, "site"),
        (RepoType.CURTOMER, "customer"),
    ],
)
def test_enums_valid_values(enum_member: object, expected: str) -> None:
    assert compare("eq", enum_member.value, expected)
