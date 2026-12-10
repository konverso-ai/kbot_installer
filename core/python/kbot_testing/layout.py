"""Repository layout rules shared by the pytest plugin, the coverage gate and the ratchet.

A unit test of ``<D>/<stem>.py`` lives in ``<D>/tests/test_<stem>.py``; under a Django app whose
``tests/`` is a package, sub-directories after ``tests`` mirror the module path
(``rest/api/tests/filters/test_label.py`` tests ``rest/api/filters/label.py``). Integration tests live
under a ``tests/integration/`` directory and map to no module.
"""

import ast
import fnmatch
import functools
import os
from collections.abc import Sequence
from itertools import pairwise
from pathlib import Path, PurePosixPath

PENDING_FILE = ".pending-tests.txt"
PENDING_HEADER = (
    "# Modules and test files not yet compliant with the KB-16839 test rules (kbot AGENTS.md -> Testing & QA).\n"
    "# One repo-relative path per line. This list may only shrink: CI rejects added lines.\n"
)
_TESTS_DIR = "tests"
_INTEGRATION_DIR = "integration"


def parse_pending(text: str) -> frozenset[str]:
    """Parse the content of a pending list.

    Args:
        text: Content of a ``.pending-tests.txt`` file.

    Returns:
        The repo-relative paths it lists, without blank lines and ``#`` comments.

    """
    return frozenset(
        stripped for line in text.splitlines() if (stripped := line.strip()) and not stripped.startswith("#")
    )


def read_pending(root: Path) -> frozenset[str]:
    """Read the pending list of a repository.

    Args:
        root: Repository root.

    Returns:
        The repo-relative paths listed in ``.pending-tests.txt``; empty when the file is absent.

    """
    path = root / PENDING_FILE
    return parse_pending(path.read_text(encoding="utf-8")) if path.is_file() else frozenset()


def is_integration_test(rel: PurePosixPath) -> bool:
    """Tell whether a test file is an integration test.

    Args:
        rel: Repo-relative path of the test file.

    Returns:
        True when a ``tests`` segment is immediately followed by an ``integration`` segment.

    """
    parts = rel.parts
    return any(part == _TESTS_DIR and following == _INTEGRATION_DIR for part, following in pairwise(parts))


def candidate_module(rel_test: PurePosixPath) -> PurePosixPath | None:
    """Compute the module a unit test file must test, whether it exists or not.

    Args:
        rel_test: Repo-relative path of a ``test_*.py`` file.

    Returns:
        The expected module path, or None when the file is not under a ``tests`` directory.

    """
    parents = rel_test.parts[:-1]
    if _TESTS_DIR not in parents:
        return None
    index = len(parents) - 1 - parents[::-1].index(_TESTS_DIR)
    stem = rel_test.name.removeprefix("test_").removesuffix(".py")
    return PurePosixPath(*parents[:index], *parents[index + 1 :], f"{stem}.py")


def module_under_test(rel_test: PurePosixPath, root: Path) -> PurePosixPath | None:
    """Map a unit test file to the module it tests.

    Args:
        rel_test: Repo-relative path of a ``test_*.py`` file.
        root: Repository root.

    Returns:
        The repo-relative module path, or None for an integration test or when the expected module
        does not exist (compared case-sensitively, also on case-insensitive file systems).

    """
    if is_integration_test(rel_test):
        return None
    candidate = candidate_module(rel_test)
    return candidate if candidate is not None and candidate.name in _file_names(root / candidate.parent) else None


@functools.cache
def _file_names(directory: Path) -> frozenset[str]:
    if not directory.is_dir():
        return frozenset()
    with os.scandir(directory) as entries:
        return frozenset(entry.name for entry in entries if entry.is_file())


def _is_omitted(rel: str, omit: Sequence[str]) -> bool:
    # Coverage makes patterns that do not start with a wildcard relative to the current directory.
    return any(fnmatch.fnmatch(rel, pattern) for pattern in omit)


def _has_code(path: Path) -> bool:
    body = ast.parse(path.read_bytes(), filename=str(path)).body
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
        body = body[1:]
    return bool(body)


def source_modules(root: Path, sources: Sequence[str], omit: Sequence[str]) -> list[PurePosixPath]:
    """List the source modules subject to the per-module coverage gate.

    Args:
        root: Repository root.
        sources: Coverage ``source`` directories, relative to ``root``.
        omit: Coverage ``omit`` patterns.

    Returns:
        Sorted repo-relative paths of the ``*.py`` files that are not omitted and contain at least
        one statement besides a docstring.

    """
    modules = set()
    for source in sources:
        for path in (root / source).rglob("*.py"):
            rel = path.relative_to(root).as_posix()
            if not _is_omitted(rel, omit) and _has_code(path):
                modules.add(PurePosixPath(rel))
    return sorted(modules)


def list_test_files(root: Path, sources: Sequence[str]) -> list[PurePosixPath]:
    """List the test files under the source directories.

    Args:
        root: Repository root.
        sources: Coverage ``source`` directories, relative to ``root``.

    Returns:
        Sorted repo-relative paths of the ``test_*.py`` files.

    """
    return sorted(
        {
            PurePosixPath(path.relative_to(root).as_posix())
            for source in sources
            for path in (root / source).rglob("test_*.py")
        }
    )


def function_body_lines(path: Path) -> frozenset[int]:
    """Collect the lines that only run when a function of the module is called.

    Args:
        path: Python source file.

    Returns:
        Line numbers of every function and method body (decorators and ``def`` lines excluded), and
        of lambda bodies that continue past the line the lambda starts on.

    """
    lines: set[int] = set()
    for node in ast.walk(ast.parse(path.read_bytes(), filename=str(path))):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.end_lineno is not None:
            lines.update(range(node.body[0].lineno, node.end_lineno + 1))
        elif isinstance(node, ast.Lambda) and node.end_lineno is not None:
            # The lambda's own line also belongs to the enclosing statement, which runs at import.
            lines.update(range(max(node.body.lineno, node.lineno + 1), node.end_lineno + 1))
    return frozenset(lines)
