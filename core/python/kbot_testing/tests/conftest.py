"""Fixtures for the self-tests of kbot_testing."""

import subprocess
import textwrap
from collections.abc import Callable, Mapping
from pathlib import Path

import pytest
from coverage import CoverageData
from pytest_mock import MockerFixture

# --- layout ---


@pytest.fixture
def make_tree(tmp_path: Path) -> Callable[[Mapping[str, str]], Path]:
    """Create files under a temporary repository root.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``make_tree({"a/b.py": "x = 1\\n"})`` writes each file (parents created) and returns the root.
    Not exercised: nothing.
    Scope: function (each test gets its own tmp_path).

    Returns:
        The file factory.

    """

    def _make(files: Mapping[str, str]) -> Path:
        for rel, content in files.items():
            path = tmp_path / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(textwrap.dedent(content), encoding="utf-8")
        return tmp_path

    return _make


# --- plugin ---


@pytest.fixture
def strict_project(pytester: pytest.Pytester) -> pytest.Pytester:
    """Provide an in-process pytest project that loads kbot_testing.plugin, with module ``pkg/mod.py``.

    Replaces: nothing (pytester runs pytest in-process inside its own temporary directory).
    Kind: fake.
    Behaviour: ``pkg/tests/test_mod.py`` maps to the existing ``pkg/mod.py``; ``pkg`` is importable;
    ``.pending-tests.txt`` is absent.
    Not exercised: the root conftest.py of a real repository.
    Scope: function (pytester is function-scoped).

    Returns:
        The pytester of the project.

    """
    pytester.makeini("[pytest]\nasyncio_default_fixture_loop_scope = function\n")
    pytester.makeconftest('pytest_plugins = ("kbot_testing.plugin",)')
    pytester.makefile(".py", **{"pkg/mod": "VALUE = 1\n"})
    pytester.syspathinsert()
    return pytester


@pytest.fixture
def compliant_test() -> str:
    """Provide the source of a test module that follows every strict rule.

    Replaces: nothing.
    Kind: data.
    Behaviour: one test named by the naming rule, with a single ``compare`` assertion.
    Not exercised: nothing.
    Scope: function (immutable string).

    Returns:
        The test module source.

    """
    return "from utils.utils_for_unit_tests import compare\n\ndef test_value_valid_is_one():\n    assert compare('eq', 1, 1)\n"


# --- coverage_gate ---


@pytest.fixture
def gate_project(make_tree: Callable[[Mapping[str, str]], Path], monkeypatch: pytest.MonkeyPatch) -> Path:
    """Provide a repository with modules ``pkg/a.py`` and ``pkg/b.py`` and their test files, as current directory.

    Replaces: the current working directory (monkeypatch.chdir) and COVERAGE_FILE (unset).
    Kind: data.
    Behaviour: each module has a ``def`` line (line 1) and a function body line (line 2); coverage reads its
    configuration (source ``pkg``, tests omitted) from the project's pyproject.toml.
    Not exercised: a real pytest-cov run.
    Scope: function (each test gets its own tmp_path).

    Returns:
        The repository root.

    """
    root = make_tree(
        {
            "pyproject.toml": """
                [tool.coverage.run]
                source = ["pkg"]
                omit = ["*/tests/*"]
            """,
            "pkg/a.py": "def f():\n    return 1\n",
            "pkg/b.py": "def g():\n    return 2\n",
            "pkg/tests/test_a.py": "",
            "pkg/tests/test_b.py": "",
            "pkg/tests/integration/test_flow.py": "",
            "pkg/tests/test_orphan.py": "",
        }
    )
    monkeypatch.chdir(root)
    monkeypatch.delenv("COVERAGE_FILE", raising=False)
    return root


@pytest.fixture
def write_coverage(gate_project: Path) -> Callable[[Mapping[str, Mapping[str, list[int]]]], None]:
    """Write the coverage data file of ``gate_project``.

    Replaces: the .coverage file a pytest-cov run would write.
    Kind: data.
    Behaviour: ``write_coverage({context: {"pkg/a.py": [1, 2]}})`` records the lines executed under each test
    context (``""`` is the import-time context).
    Not exercised: line measurement by coverage.py.
    Scope: function (writes into the test's tmp_path).

    Returns:
        The writer.

    """

    def _write(contexts: Mapping[str, Mapping[str, list[int]]]) -> None:
        data = CoverageData(basename=str(gate_project / ".coverage"))
        for context, files in contexts.items():
            data.set_context(context)
            data.add_lines({str((gate_project / rel).resolve()): lines for rel, lines in files.items()})
        data.write()

    return _write


# --- ratchet ---


@pytest.fixture
def git_base(make_tree: Callable[[Mapping[str, str]], Path], monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture):
    """Serve files of a fake base revision to ``git show`` and use a temporary working tree as current directory.

    Replaces: kbot_testing.ratchet.subprocess.run.
    Kind: fake.
    Behaviour: ``git_base(base={...}, head={...})`` writes ``head`` files in the working tree; ``git show <rev>:<path>``
    prints ``base[path]`` with exit code 0, or fails with exit code 128 when ``path`` is not in ``base``.
    Not exercised: the git CLI and revision resolution.
    Scope: function (each test gets its own tmp_path).

    Returns:
        The setup function.

    """

    def _setup(base: Mapping[str, str], head: Mapping[str, str]) -> None:
        def show(args: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
            path = args[-1].split(":", 1)[1]
            content = base.get(path)
            return subprocess.CompletedProcess(args, 128 if content is None else 0, stdout=content or "", stderr="")

        mocker.patch("kbot_testing.ratchet.subprocess.run", autospec=True, side_effect=show)
        monkeypatch.chdir(make_tree(head))

    return _setup
