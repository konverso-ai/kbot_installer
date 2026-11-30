"""Tests for kbot_testing.coverage_gate."""

import pytest

from kbot_testing.coverage_gate import main
from utils.utils_for_unit_tests import compare

A_TEST = "pkg/tests/test_a.py::test_f_valid_x|run"
B_TEST = "pkg/tests/test_b.py::test_g_valid_x|run"


@pytest.mark.parametrize(
    ("contexts", "argv", "expected"),
    [
        pytest.param(
            {"": {"pkg/a.py": [1], "pkg/b.py": [1]}, A_TEST: {"pkg/a.py": [2]}, B_TEST: {"pkg/b.py": [2]}},
            [],
            0,
            id="own-tests-cover",
        ),
        pytest.param(
            {"": {"pkg/a.py": [1], "pkg/b.py": [1]}, A_TEST: {"pkg/a.py": [2], "pkg/b.py": [2]}},
            [],
            1,
            id="other-test-covers",
        ),
        pytest.param(
            {"": {"pkg/a.py": [1], "pkg/b.py": [1]}, A_TEST: {"pkg/a.py": [2], "pkg/b.py": [2]}},
            ["--threshold", "50"],
            0,
            id="module-level-line-counts-anywhere",
        ),
        pytest.param(
            {"": {"pkg/a.py": [1], "pkg/b.py": [1]}, A_TEST: {"pkg/a.py": [2]}},
            ["--only", "pkg/a.py"],
            0,
            id="only",
        ),
        pytest.param({"": {"pkg/a.py": [1, 2], "pkg/b.py": [1, 2]}}, [], 2, id="no-test-contexts"),
        pytest.param({}, [], 1, id="no-data"),
        pytest.param({}, ["--only", "pkg/missing.py"], 2, id="only-unknown"),
    ],
)
def test_main_valid_returns_gate_status(write_coverage, contexts, argv, expected) -> None:
    write_coverage(contexts)

    assert compare("eq", main(argv), expected)


@pytest.mark.parametrize(
    ("contexts", "pending"),
    [
        pytest.param({"": {"pkg/a.py": [1], "pkg/b.py": [1]}, A_TEST: {"pkg/a.py": [2]}}, "pkg/b.py\n", id="one-pending"),
        pytest.param({"": {"pkg/a.py": [1, 2]}}, "pkg/a.py\npkg/b.py\n", id="all-pending-without-test-contexts"),
    ],
)
def test_main_valid_skips_pending_modules(gate_project, write_coverage, contexts, pending) -> None:
    write_coverage(contexts)
    (gate_project / ".pending-tests.txt").write_text(pending, encoding="utf-8")

    assert compare("eq", main([]), 0)


def test_main_valid_reports_module_below_threshold(write_coverage, capsys) -> None:
    write_coverage({"": {"pkg/a.py": [1], "pkg/b.py": [1]}, A_TEST: {"pkg/a.py": [2], "pkg/b.py": [2]}})
    main([])

    assert compare("in", "  50.0%  pkg/b.py  2\n", capsys.readouterr().out)


def test_main_valid_init_pending_lists_modules_and_unchecked_tests(gate_project) -> None:
    main(["--init-pending"])

    assert compare(
        "eq",
        (gate_project / ".pending-tests.txt").read_text(encoding="utf-8").splitlines()[2:],
        ["pkg/a.py", "pkg/b.py", "pkg/tests/integration/test_flow.py", "pkg/tests/test_orphan.py"],
    )
