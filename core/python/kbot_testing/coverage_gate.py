"""Per-module coverage gate: each module must be covered by its own unit test file.

Run after ``pytest --cov --cov-context=test``::

    python -m kbot_testing.coverage_gate [--threshold 90] [--only PATH ...] [--init-pending]

A line of a module counts as covered when its own test file executed it, or when it is a
module-level line (import, ``def``, ``class``, constant) executed by any test or at import time.
Modules and test files listed in ``.pending-tests.txt`` are skipped.
"""

import argparse
import re
import sys
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path, PurePosixPath

import coverage
from coverage.results import format_lines

from kbot_testing.layout import (
    PENDING_FILE,
    PENDING_HEADER,
    function_body_lines,
    list_test_files,
    module_under_test,
    read_pending,
    source_modules,
)

_EXIT_OK, _EXIT_BELOW, _EXIT_USAGE = 0, 1, 2


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m kbot_testing.coverage_gate", description=__doc__.splitlines()[0])
    parser.add_argument("--threshold", type=int, default=90, help="minimum line coverage per module, in percent")
    parser.add_argument("--only", action="append", default=[], metavar="PATH", help="check only this module")
    parser.add_argument("--init-pending", action="store_true", help=f"write {PENDING_FILE} with every module")
    return parser.parse_args(argv)


def _init_pending(root: Path, modules: list[PurePosixPath], sources: Sequence[str]) -> int:
    # Integration tests, unmappable unit tests and tests of omitted modules are listed by file.
    checked = set(modules)
    tests = [test for test in list_test_files(root, sources) if module_under_test(test, root) not in checked]
    entries = sorted({str(path) for path in [*modules, *tests]})
    (root / PENDING_FILE).write_text(PENDING_HEADER + "".join(f"{entry}\n" for entry in entries), encoding="utf-8")
    print(f"{PENDING_FILE}: {len(entries)} entries written")  # noqa: T201
    return _EXIT_OK


def _test_files_by_module(contexts: set[str], root: Path) -> dict[PurePosixPath, list[str]]:
    by_module: dict[PurePosixPath, list[str]] = defaultdict(list)
    for test_file in sorted({context.split("::", 1)[0] for context in contexts if "::" in context}):
        module = module_under_test(PurePosixPath(test_file), root)
        if module is not None:
            by_module[module].append(test_file)
    return by_module


def main(argv: Sequence[str] | None = None) -> int:
    """Check the per-module coverage of the repository in the current directory.

    Args:
        argv: Command-line arguments; ``sys.argv[1:]`` when None.

    Returns:
        0 when every checked module reaches the threshold, 1 when one does not, 2 on usage errors.

    """
    args = _parse_args(argv)
    root = Path.cwd()
    cov = coverage.Coverage()
    sources = list(cov.config.source or [])
    modules = source_modules(root, sources, list(cov.config.run_omit or []))
    if args.init_pending:
        return _init_pending(root, modules, sources)
    pending = read_pending(root)
    modules = [module for module in modules if str(module) not in pending]
    if args.only:
        unknown = sorted(set(args.only) - {str(module) for module in modules})
        if unknown:
            print(f"not a checked source module: {', '.join(unknown)}", file=sys.stderr)  # noqa: T201
            return _EXIT_USAGE
        modules = [module for module in modules if str(module) in args.only]
    cov.load()
    data = cov.get_data()
    contexts = data.measured_contexts()
    if modules and data.measured_files() and not contexts - {""}:
        print("coverage data has no test contexts: run pytest with --cov-context=test", file=sys.stderr)  # noqa: T201
        return _EXIT_USAGE
    tests_by_module = _test_files_by_module(contexts, root)
    failures = []
    for module in modules:
        path = str((root / module).resolve())
        statements = set(cov.analysis2(path)[1])
        anywhere = set(data.lines(path) or [])
        own: set[int] = set()
        if tests_by_module.get(module):
            data.set_query_contexts([f"^{re.escape(test_file)}::" for test_file in tests_by_module[module]])
            own = set(data.lines(path) or [])
            data.set_query_contexts(None)
        covered = statements & (own | (anywhere - function_body_lines(root / module)))
        percent = 100.0 * len(covered) / len(statements) if statements else 100.0
        if percent < args.threshold:
            failures.append((percent, str(module), format_lines(statements, statements - covered)))
    for percent, module, missing in sorted(failures):
        print(f"{percent:6.1f}%  {module}  {missing}")  # noqa: T201
    print(  # noqa: T201
        f"{len(modules)} modules checked, {len(failures)} below {args.threshold}% "
        f"(lines credited by the module's own test file; {len(pending)} pending entries skipped)"
    )
    return _EXIT_BELOW if failures else _EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
