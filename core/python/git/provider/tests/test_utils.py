"""Tests for the utils module."""

import pytest

from git.provider.utils import FileInfo, build_latest_description_key, build_object_key
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    ("field", "expected"),
    [
        ("name", "test_product"),
        ("host", "nexus.example.com"),
        ("repository", "raw"),
        ("branch", "master"),
        ("size", 0),
        ("temp_path", ""),
    ],
)
def test_fileinfo_valid_keeps_fields_and_defaults(make_file_info: FileInfo, field: str, expected: object) -> None:
    """FileInfo keeps given fields and defaults size/temp_path."""
    assert compare("eq", getattr(make_file_info, field), expected)


def test_fileinfo_valid_url_property(make_file_info: FileInfo) -> None:
    """The url property is derived from host, repository, branch and name."""
    assert compare(
        "eq",
        make_file_info.url,
        "https://nexus.example.com/repository/raw/master/test_product/test_product_latest.tar.gz",
    )


def test_fileinfo_valid_filename_property(make_file_info: FileInfo) -> None:
    """The filename property is derived from the name."""
    assert compare("eq", make_file_info.filename, "test_product_latest.tar.gz")


@pytest.mark.parametrize(
    ("branch", "commit_id", "expected"),
    [
        ("dev", None, "dev/repo/repo_latest.tar.gz"),
        (None, None, "master/repo/repo_latest.tar.gz"),
        ("dev", "abc123", "dev/repo/repo_abc123.tar.gz"),
    ],
)
def test_build_object_key_valid_returns_key(branch: str | None, commit_id: str | None, expected: str) -> None:
    """The key defaults to master and latest."""
    assert compare("eq", build_object_key("repo", branch, commit_id), expected)


@pytest.mark.parametrize(
    ("branch", "expected"),
    [("dev", "dev/repo/description_latest.json"), (None, "master/repo/description_latest.json")],
)
def test_build_latest_description_key_valid_returns_key(branch: str | None, expected: str) -> None:
    """The description key defaults to master."""
    assert compare("eq", build_latest_description_key("repo", branch), expected)
