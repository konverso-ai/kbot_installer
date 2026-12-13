"""Tests for kbot_testing.layout."""

from pathlib import Path, PurePosixPath

import pytest

from kbot_testing.layout import (
    PENDING_FILE,
    candidate_module,
    function_body_lines,
    is_integration_test,
    list_test_files,
    module_under_test,
    parse_pending,
    read_pending,
    source_modules,
)
from utils.utils_for_unit_tests import compare


def test_parse_pending_valid_skips_comments_and_blank_lines() -> None:
    assert compare("eq", parse_pending("# header\n\n a/b.py \nc/d.py\n"), frozenset({"a/b.py", "c/d.py"}))


@pytest.mark.parametrize(
    ("files", "expected"),
    [
        pytest.param({PENDING_FILE: "# header\na/b.py\n"}, frozenset({"a/b.py"}), id="present"),
        pytest.param({}, frozenset(), id="absent"),
    ],
)
def test_read_pending_valid_reads_repository_list(make_tree, files, expected) -> None:
    assert compare("eq", read_pending(make_tree(files)), expected)


@pytest.mark.parametrize(
    ("rel", "expected"),
    [
        ("a/tests/integration/test_x.py", True),
        ("a/tests/integration/sub/test_x.py", True),
        ("a/tests/test_x.py", False),
        ("a/integration/tests/test_x.py", False),
    ],
)
def test_is_integration_test_valid_detects_tests_integration(rel, expected) -> None:
    assert compare("eq", is_integration_test(PurePosixPath(rel)), expected)


@pytest.mark.parametrize(
    ("rel_test", "expected"),
    [
        ("rest/api/tests/filters/test_label.py", PurePosixPath("rest/api/filters/label.py")),
        (
            "core/python/utils/cache/tests/test_kb_result_db_cache.py",
            PurePosixPath("core/python/utils/cache/kb_result_db_cache.py"),
        ),
        ("core/python/tests/test_Bot.py", PurePosixPath("core/python/Bot.py")),
        ("x/tests/test___init__.py", PurePosixPath("x/__init__.py")),
        ("x/tests/a/tests/test_b.py", PurePosixPath("x/tests/a/b.py")),
        pytest.param("x/test_y.py", None, id="outside-tests"),
    ],
)
def test_candidate_module_valid_mirrors_test_path(rel_test, expected) -> None:
    assert compare("eq", candidate_module(PurePosixPath(rel_test)), expected)


@pytest.mark.parametrize(
    ("files", "rel_test", "expected"),
    [
        pytest.param(["rest/api/filters/label.py"], "rest/api/tests/filters/test_label.py", PurePosixPath("rest/api/filters/label.py"), id="mirror"),
        pytest.param(["core/python/Bot.py"], "core/python/tests/test_Bot.py", PurePosixPath("core/python/Bot.py"), id="top-level"),
        pytest.param(["x/__init__.py"], "x/tests/test___init__.py", PurePosixPath("x/__init__.py"), id="init"),
        pytest.param([], "x/tests/test_y.py", None, id="missing-module"),
        pytest.param(["x/Logger.py"], "x/tests/test_logger.py", None, id="case-mismatch"),
        pytest.param(["x/y.py"], "x/tests/integration/test_y.py", None, id="integration"),
        pytest.param(["y.py"], "test_y.py", None, id="outside-tests"),
    ],
)
def test_module_under_test_valid_maps_existing_module(make_tree, files, rel_test, expected) -> None:
    root = make_tree(dict.fromkeys(files, "VALUE = 1\n"))

    assert compare("eq", module_under_test(PurePosixPath(rel_test), root), expected)


def test_source_modules_valid_keeps_modules_with_code(make_tree) -> None:
    root = make_tree(
        {
            "pkg/code.py": "VALUE = 1\n",
            "pkg/docstring_only.py": '"""Only a docstring."""\n',
            "pkg/empty.py": "",
            "pkg/tests/test_code.py": "VALUE = 1\n",
            "pkg/sub/deep.py": '"""Doc."""\nVALUE = 2\n',
            "other/ignored.py": "VALUE = 3\n",
        }
    )

    assert compare(
        "eq",
        source_modules(root, ["pkg"], ["*/tests/*"]),
        [PurePosixPath("pkg/code.py"), PurePosixPath("pkg/sub/deep.py")],
    )


def test_list_test_files_valid_lists_test_modules_under_sources(make_tree) -> None:
    root = make_tree({"pkg/tests/test_a.py": "", "pkg/tests/conftest.py": "", "pkg/b.py": "", "other/tests/test_c.py": ""})

    assert compare("eq", list_test_files(root, ["pkg"]), [PurePosixPath("pkg/tests/test_a.py")])


def test_function_body_lines_valid_collects_function_and_multiline_lambda_bodies(tmp_path: Path) -> None:
    source = tmp_path / "mod.py"
    source.write_text(
        "import os\n"  # 1
        "@staticmethod\n"  # 2
        "def f():\n"  # 3
        "    return 1\n"  # 4
        "class C:\n"  # 5
        "    async def m(self):\n"  # 6
        "        return 2\n"  # 7
        "ONE_LINE = lambda: 3\n"  # 8
        "MULTI = (lambda:\n"  # 9
        "    4)\n",  # 10
        encoding="utf-8",
    )

    assert compare("eq", function_body_lines(source), frozenset({4, 7, 10}))
