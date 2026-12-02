"""Pytest plugin enforcing the Konverso test rules (KB-16839).

Loaded by each repository's root ``conftest.py`` through ``pytest_plugins``. It provides:

- a parent-product guard: the test venv must contain every parent product of ``description.xml``;
- the unit/integration split: tests under ``tests/integration/`` get the ``integration`` marker;
- strict checks at collection, reported as collection errors of the test module: one assertion per
  test, no branching or loops, naming, no test classes, one module per unit test file; entries of
  ``.pending-tests.txt`` are exempt;
- side-effect isolation: network, database connections and sub-processes raise
  ``ForbiddenSideEffect`` in unit tests, and ``os.environ`` is restored after every test;
- the ``import_isolated`` fixture, the only sanctioned way to import a module against stubs.
"""

import ast
import errno
import functools
import importlib
import importlib.util
import inspect
import os
import re
import shutil
import socket
import subprocess
import sys
import sysconfig
import textwrap
from collections.abc import Callable, Generator, Iterator, Mapping, Sequence
from pathlib import Path, PurePosixPath
from types import ModuleType
from typing import NoReturn

import pytest
import xmltodict

from kbot_testing.layout import PENDING_FILE, candidate_module, is_integration_test, module_under_test, read_pending

TEST_NAME = re.compile(r"^test_[a-z0-9]+(?:_[a-z0-9]+)*_(valid|invalid)_[a-z0-9_]+$")
_EXPECTATION_SUFFIXES = ("raises", "warns", "deprecated_call")
_BRANCHING = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.TryStar, ast.Match)
_INTEGRATION = "integration"


class ForbiddenSideEffect(BaseException):  # BaseException: must not be swallowed by ``except Exception``
    """Raised when a unit test performs real I/O that must be mocked."""

    def __init__(self, action: str) -> None:
        """Build the error for one forbidden action.

        Args:
            action: Name of the forbidden call.

        """
        super().__init__(f"{action} is forbidden in unit tests: mock it, or move the test under tests/integration/")


def pytest_configure(config: pytest.Config) -> None:
    """Register the ``integration`` marker.

    Args:
        config: Pytest configuration.

    """
    config.addinivalue_line("markers", f"{_INTEGRATION}: uses real infrastructure; run with make test-integration")


def _parent_names(description: Path) -> list[str]:
    product = xmltodict.parse(description.read_bytes()).get("product") or {}
    parents = (product.get("parents") or {}).get("parent") or []
    return [parent["@name"] for parent in ([parents] if isinstance(parents, dict) else parents)]


def missing_parents(description: Path, purelib: Path) -> list[str]:
    """List the parent products of a product that are not installed in a venv.

    Args:
        description: The product's ``description.xml``.
        purelib: The venv's ``site-packages`` directory.

    Returns:
        Sorted names of the direct or transitive parents whose ``installer/<name>/description.xml`` is
        absent from ``purelib``.

    """
    missing: set[str] = set()
    seen: set[str] = set()
    queue = _parent_names(description)
    while queue:
        name = queue.pop(0)
        if name in seen:
            continue
        seen.add(name)
        installed = purelib / "installer" / name / "description.xml"
        if installed.is_file():
            queue.extend(_parent_names(installed))
        else:
            missing.add(name)
    return sorted(missing)


def pytest_sessionstart(session: pytest.Session) -> None:
    """Stop the session when the test venv lacks a parent product or the pending list names a missing file.

    Args:
        session: Pytest session.

    """
    root = session.config.rootpath
    errors = [
        f"{PENDING_FILE}: {entry}: no such file" for entry in sorted(read_pending(root)) if not (root / entry).exists()
    ]
    description = root / "description.xml"
    missing = missing_parents(description, Path(sysconfig.get_paths()["purelib"])) if description.is_file() else []
    if missing:
        errors.append(
            f"Test venv is missing parent products: {', '.join(missing)}. Run `uv sync --locked` (or `make test`)."
        )
    if errors:
        pytest.exit("\n".join(errors), returncode=pytest.ExitCode.USAGE_ERROR)


def _callee(node: ast.Call) -> str:
    return _dotted_tail(node.func)


def _dotted_tail(node: ast.expr) -> str:
    if isinstance(node, ast.Call):
        return _dotted_tail(node.func)
    if isinstance(node, ast.Attribute):
        return node.attr
    return node.id if isinstance(node, ast.Name) else ""


def _fixtures_defined_in(path: Path) -> list[str]:
    return [
        node.name
        for node in ast.parse(path.read_bytes(), filename=str(path)).body
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        and any(_dotted_tail(decorator) == "fixture" for decorator in node.decorator_list)
    ]


def check_test_function(function: Callable[..., object], name: str) -> list[str]:
    """Check one test function against the strict test rules.

    Args:
        function: The test function.
        name: Its name, without parametrization suffix.

    Returns:
        One reason per violated rule; empty when the test is compliant.

    """
    reasons = []
    if not TEST_NAME.fullmatch(name):
        reasons.append(f"test name must match {TEST_NAME.pattern}")
    definition = ast.parse(textwrap.dedent(inspect.getsource(function))).body[0]
    body = definition.body if isinstance(definition, ast.FunctionDef | ast.AsyncFunctionDef) else []
    nodes = [node for statement in body for node in ast.walk(statement)]
    assertions = sum(isinstance(node, ast.Assert) for node in nodes)
    for call in (node for node in nodes if isinstance(node, ast.Call)):
        callee = _callee(call)
        if callee.startswith("assert"):
            assertions += 1
            if isinstance(call.func, ast.Name):
                reasons.append(f"assertion helper {callee}() is forbidden: assert in the test itself")
        elif callee.endswith(_EXPECTATION_SUFFIXES):
            assertions += 1
    if assertions != 1:
        reasons.append(f"exactly one assertion required (found {assertions})")
    if any(isinstance(node, _BRANCHING) for node in nodes):
        reasons.append("no branching or loops in tests: use @pytest.mark.parametrize")
    return reasons


def _relative(path: Path, root: Path) -> PurePosixPath | None:
    try:
        return PurePosixPath(path.relative_to(root).as_posix())
    except ValueError:
        return None


def _defined_in(function: Callable[..., object], path: Path) -> bool:
    # Generated tests (e.g. pytest-bdd scenarios) have their source elsewhere: nothing to inspect.
    source = inspect.getsourcefile(function)
    return source is not None and Path(source).resolve() == path.resolve()


def _module_violations(module: pytest.Module, collected: list[pytest.Item | pytest.Collector]) -> list[str]:
    root = module.config.rootpath
    rel = _relative(module.path, root)
    if rel is None:
        return []
    integration = is_integration_test(rel)
    target = None if integration else module_under_test(rel, root)
    pending = read_pending(root)
    if str(rel) in pending or (target is not None and str(target) in pending):
        return []
    errors = []
    if not integration and target is None:
        errors.append(f"unit test file maps to no module (expected {candidate_module(rel)})")
    errors.extend(
        f"{name}: fixtures belong in tests/conftest.py (one section per module)"
        for name in _fixtures_defined_in(module.path)
    )
    checked: set[object] = set()
    for node in collected:
        if isinstance(node, pytest.Class):
            errors.append(f"{node.name}: test classes are forbidden: use module-level test functions")
        elif (
            isinstance(node, pytest.Function) and node.function not in checked and _defined_in(node.function, node.path)
        ):
            checked.add(node.function)
            errors.extend(
                f"{node.originalname}: {reason}" for reason in check_test_function(node.function, node.originalname)
            )
    return errors


def _checks_rules(config: pytest.Config) -> bool:
    # Every pytest-xdist worker collects the same modules: the first one checks them for all.
    return str(getattr(config, "workerinput", {}).get("workerid", "gw0")) == "gw0"


@pytest.hookimpl(wrapper=True)
def pytest_make_collect_report(
    collector: pytest.Collector,
) -> Generator[None, pytest.CollectReport, pytest.CollectReport]:
    """Turn strict rule violations of a test module into a collection error of that module.

    Under pytest-xdist only the first worker checks (the collection error stops the session), and deselected
    tests are checked too.

    Args:
        collector: The node being collected.

    Yields:
        Control to the default collection.

    Returns:
        The collection report, failed when the module breaks a rule.

    """
    report = yield
    if isinstance(collector, pytest.Module) and report.passed and _checks_rules(collector.config):
        errors = _module_violations(collector, list(report.result))
        if errors:
            report.outcome = "failed"
            report.longrepr = "strict test rules violated (kbot AGENTS.md -> Testing & QA):\n" + "\n".join(errors)
            report.result = []
    return report


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Mark the tests under ``tests/integration/`` as ``integration``, before ``-m`` deselection.

    Args:
        config: Pytest configuration.
        items: Collected test items.

    """
    for item in items:
        rel = _relative(item.path, config.rootpath)
        if rel is not None and is_integration_test(rel):
            item.add_marker(_INTEGRATION)


def _forbid(action: str) -> Callable[..., NoReturn]:
    def forbidden(*_args: object, **_kwargs: object) -> NoReturn:
        raise ForbiddenSideEffect(action)

    return forbidden


_Command = str | bytes | os.PathLike[str] | os.PathLike[bytes]


def _forbidden_popen_init(
    _self: object,
    args: _Command | Sequence[_Command],
    *_args: object,
    executable: _Command | None = None,
    cwd: _Command | None = None,
    shell: bool = False,
    **_kwargs: object,
) -> NoReturn:
    # A missing program fails like the real Popen without spawning anything (dulwich probes absent hooks so).
    command = executable or args
    program = os.fsdecode(command if isinstance(command, str | bytes | os.PathLike) else command[0])
    found = shutil.which(program) if os.sep not in program else Path(os.fsdecode(cwd or ""), program).is_file()
    if not shell and not found:
        raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), program)
    action = "subprocess.Popen"
    raise ForbiddenSideEffect(action)


@functools.cache
def _side_effect_targets() -> list[tuple[object, str, Callable[..., NoReturn]]]:
    targets: list[tuple[object, str, Callable[..., NoReturn]]] = [
        (socket.socket, "connect", _forbid("socket.connect")),
        (socket.socket, "connect_ex", _forbid("socket.connect_ex")),
        (socket, "getaddrinfo", _forbid("socket.getaddrinfo")),
        (subprocess.Popen, "__init__", _forbidden_popen_init),
        (os, "system", _forbid("os.system")),
    ]
    if importlib.util.find_spec("psycopg") is not None:
        psycopg = importlib.import_module("psycopg")
        targets += [
            (psycopg.Connection, "connect", _forbid("psycopg.connect")),
            (psycopg, "connect", _forbid("psycopg.connect")),
        ]
    if importlib.util.find_spec("django") is not None:
        base = importlib.import_module("django.db.backends.base.base")
        targets.append((base.BaseDatabaseWrapper, "ensure_connection", _forbid("Django database connection")))
    return targets


@pytest.fixture(autouse=True)
def _kbot_testing_isolation(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Forbid real I/O in unit tests and restore the environment after every test.

    Replaces: socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo, subprocess.Popen.__init__,
    os.system, psycopg.Connection.connect, psycopg.connect, django BaseDatabaseWrapper.ensure_connection
    (unit tests only).
    Kind: stub.
    Behaviour: each replaced call raises ForbiddenSideEffect, except Popen of a program that does not exist, which
    raises FileNotFoundError like the real call; os.environ is restored at teardown.
    Not exercised: real network, database and sub-process access.
    Scope: function (every test starts from the same environment).

    Yields:
        None, while the test runs.

    """
    environ = dict(os.environ)
    if request.node.get_closest_marker(_INTEGRATION) is None:
        for owner, attribute, replacement in _side_effect_targets():
            monkeypatch.setattr(owner, attribute, replacement)
    yield
    os.environ.clear()
    os.environ.update(environ)


def _restore_modules(saved: Mapping[str, ModuleType]) -> None:
    for name, module in list(sys.modules.items()):
        original = saved.get(name)
        if module is original:
            continue
        parent_name, _, child = name.rpartition(".")
        parent = sys.modules.get(parent_name) if parent_name else None
        if parent is not None and getattr(parent, child, None) is module:
            if original is None:
                delattr(parent, child)
            else:
                setattr(parent, child, original)
        if original is None:
            del sys.modules[name]
        else:
            sys.modules[name] = original
    for name in saved.keys() - sys.modules.keys():
        sys.modules[name] = saved[name]


@pytest.fixture
def import_isolated() -> Iterator[Callable[..., ModuleType]]:
    """Import a module afresh, optionally against stub modules, and undo it after the test.

    Replaces: the sys.modules entries named in ``stubs``, and the imported module itself.
    Kind: stub.
    Behaviour: ``import_isolated("pkg.mod", stubs={"dep": stub})`` installs the stubs in sys.modules,
    re-imports ``pkg.mod`` and returns it; at teardown every sys.modules entry and parent-package attribute
    added or replaced during the test is restored.
    Not exercised: the real modules replaced by the stubs.
    Scope: function (sys.modules is process-wide state).

    Yields:
        The import function ``(module_name, stubs=None) -> module``.

    """
    saved = dict(sys.modules)

    def _import(module_name: str, stubs: Mapping[str, ModuleType] | None = None) -> ModuleType:
        sys.modules.update(stubs or {})
        sys.modules.pop(module_name, None)
        return importlib.import_module(module_name)

    yield _import
    _restore_modules(saved)
