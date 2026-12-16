"""Tests for installer_support.thirdparty_env."""

import os
from collections.abc import Callable
from pathlib import Path

import pytest

from installer_support.thirdparty_env import (
    parse_env_file,
    prepend_thirdparty_ld_library_path,
    resolve_pg_dir,
    resolve_pg_dir_str,
    resolve_pg_version,
    resolve_site_packages_dir,
    thirdparty_ld_library_path,
)
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    "content, base_vars, expected",
    [
        pytest.param(
            "PYTHON_VERSION=3.10\nPYTHON_DIR=${THIRDPARTY_HOME}/Python-${PYTHON_VERSION}\n",
            {"THIRDPARTY_HOME": "/opt/tp"},
            {"PYTHON_VERSION": "3.10", "PYTHON_DIR": "/opt/tp/Python-3.10"},
            id="braced-references-resolve-against-base-and-previous",
        ),
        pytest.param("A=1\nB=$A/x\n", None, {"A": "1", "B": "1/x"}, id="bare-reference"),
        pytest.param("# only a comment\n\n   \n", None, {}, id="comments-and-blank-lines"),
        pytest.param("FOO=${MISSING}/bar\n", None, {"FOO": "/bar"}, id="unknown-reference-is-empty"),
        pytest.param("A=\"quoted value\"\nB='single'\n", None, {"A": "quoted value", "B": "single"}, id="quotes"),
        pytest.param("not an assignment\nA=1\n", None, {"A": "1"}, id="non-assignment-ignored"),
    ],
)
def test_parseenvfile_valid_returns_assigned_variables(
    tmp_path: Path, content: str, base_vars: dict[str, str] | None, expected: dict[str, str]
) -> None:
    env_file = tmp_path / "versions.env"
    env_file.write_text(content, encoding="utf-8")

    assert compare("eq", parse_env_file(env_file, base_vars), expected)


def test_resolvepgdir_valid_resolves_from_versions_env(
    tmp_path: Path, write_versions_env: Callable[..., Path]
) -> None:
    thirdparty = write_versions_env(tmp_path)

    assert compare("eq", resolve_pg_dir(tmp_path), thirdparty / "postgresql-11.5")


@pytest.mark.parametrize("content", [None, "PYTHON_VERSION=3.10.15\n"], ids=["no-file", "no-pg-dir"])
def test_resolvepgdir_valid_returns_none_when_unresolvable(
    tmp_path: Path, write_versions_env: Callable[..., Path], content: str | None
) -> None:
    write_versions_env(tmp_path, content)

    assert compare("is", resolve_pg_dir(tmp_path), None)


def test_resolvepgversion_valid_resolves_from_versions_env(
    tmp_path: Path, write_versions_env: Callable[..., Path]
) -> None:
    write_versions_env(tmp_path)

    assert compare("eq", resolve_pg_version(tmp_path), "11.5")


@pytest.mark.parametrize("content", [None, "PYTHON_VERSION=3.12.13\n"], ids=["no-file", "no-pg-version"])
def test_resolvepgversion_valid_returns_none_when_unresolvable(
    tmp_path: Path, write_versions_env: Callable[..., Path], content: str | None
) -> None:
    write_versions_env(tmp_path, content)

    assert compare("is", resolve_pg_version(tmp_path), None)


@pytest.mark.parametrize(
    "content, python_dir",
    [
        pytest.param(
            "PYTHON_MAJOR_VERSION=3.11\nPYTHON_DIR=${THIRDPARTY_HOME}/Python-3.11.1\n",
            "Python-3.11.1/lib/python3.11/site-packages",
            id="explicit-major-version",
        ),
        pytest.param(
            "PYTHON_VERSION=3.10.15\nPYTHON_DIR=${THIRDPARTY_HOME}/Python-3.10.15\n",
            "Python-3.10.15/lib/python3.10/site-packages",
            id="major-version-from-full-version",
        ),
    ],
)
def test_resolvesitepackagesdir_valid_builds_the_site_packages_path(
    tmp_path: Path, write_versions_env: Callable[..., Path], content: str, python_dir: str
) -> None:
    thirdparty = write_versions_env(tmp_path, content)

    assert compare("eq", resolve_site_packages_dir(tmp_path), thirdparty / python_dir)


@pytest.mark.parametrize(
    "content",
    [
        pytest.param(None, id="no-file"),
        pytest.param("PYTHON_VERSION=3.10.15\n", id="no-python-dir"),
        pytest.param("PYTHON_DIR=${THIRDPARTY_HOME}/Python\n", id="no-python-version"),
    ],
)
def test_resolvesitepackagesdir_valid_returns_none_when_unresolvable(
    tmp_path: Path, write_versions_env: Callable[..., Path], content: str | None
) -> None:
    write_versions_env(tmp_path, content)

    assert compare("is", resolve_site_packages_dir(tmp_path), None)


def test_thirdpartyldlibrarypath_valid_keeps_existing_dirs_in_env_order(
    tmp_path: Path, write_versions_env: Callable[..., Path]
) -> None:
    thirdparty = write_versions_env(tmp_path)
    (thirdparty / "postgresql-11.5" / "lib").mkdir(parents=True)
    (thirdparty / "openssl-3.6.2" / "lib64").mkdir(parents=True)

    expected = f"{thirdparty / 'postgresql-11.5' / 'lib'}:{thirdparty / 'openssl-3.6.2' / 'lib64'}"
    assert compare("eq", thirdparty_ld_library_path(tmp_path), expected)


def test_thirdpartyldlibrarypath_valid_lists_a_shared_dir_once(
    tmp_path: Path, write_versions_env: Callable[..., Path]
) -> None:
    thirdparty = write_versions_env(tmp_path, "PYTHON_DIR=${THIRDPARTY_HOME}/x\nPG_DIR=${THIRDPARTY_HOME}/x\n")
    (thirdparty / "x" / "lib").mkdir(parents=True)

    assert compare("eq", thirdparty_ld_library_path(tmp_path), str(thirdparty / "x" / "lib"))


@pytest.mark.parametrize("content", [None, "PYTHON_VERSION=3.10.15\n", "PG_DIR=${THIRDPARTY_HOME}/absent\n"])
def test_thirdpartyldlibrarypath_valid_returns_none_without_library_dir(
    tmp_path: Path, write_versions_env: Callable[..., Path], content: str | None
) -> None:
    write_versions_env(tmp_path, content)

    assert compare("is", thirdparty_ld_library_path(tmp_path), None)


def test_resolvepgdirstr_valid_resolves_as_string(tmp_path: Path, write_versions_env: Callable[..., Path]) -> None:
    thirdparty = write_versions_env(tmp_path)

    assert compare("eq", resolve_pg_dir_str(tmp_path), str(thirdparty / "postgresql-11.5"))


def test_resolvepgdirstr_valid_returns_none_without_versions_env(tmp_path: Path) -> None:
    assert compare("is", resolve_pg_dir_str(tmp_path), None)


@pytest.mark.parametrize(
    "initial, expected",
    [
        pytest.param("", "{pg_lib}", id="empty"),
        pytest.param("/already/there", "{pg_lib}:/already/there", id="prepended-to-existing"),
        pytest.param("/already/there:{pg_lib}", "/already/there:{pg_lib}", id="already-present-untouched"),
    ],
)
def test_prependthirdpartyldlibrarypath_valid_prepends_missing_dirs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    write_versions_env: Callable[..., Path],
    initial: str,
    expected: str,
) -> None:
    pg_lib = write_versions_env(tmp_path) / "postgresql-11.5" / "lib"
    pg_lib.mkdir(parents=True)
    monkeypatch.setenv("LD_LIBRARY_PATH", initial.format(pg_lib=pg_lib))

    prepend_thirdparty_ld_library_path(tmp_path)

    assert compare("eq", os.environ["LD_LIBRARY_PATH"], expected.format(pg_lib=pg_lib))


def test_prependthirdpartyldlibrarypath_valid_is_idempotent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, write_versions_env: Callable[..., Path]
) -> None:
    pg_lib = write_versions_env(tmp_path) / "postgresql-11.5" / "lib"
    pg_lib.mkdir(parents=True)
    monkeypatch.delenv("LD_LIBRARY_PATH", raising=False)

    prepend_thirdparty_ld_library_path(tmp_path)
    prepend_thirdparty_ld_library_path(tmp_path)

    assert compare("eq", os.environ["LD_LIBRARY_PATH"], str(pg_lib))


def test_prependthirdpartyldlibrarypath_valid_leaves_env_untouched_without_thirdparty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("LD_LIBRARY_PATH", raising=False)

    prepend_thirdparty_ld_library_path(tmp_path)

    assert compare("not_in", "LD_LIBRARY_PATH", os.environ)
