"""Tests for kbot_testing.plugin."""

import os
import socket
import subprocess
import types

import psycopg
import pytest

from kbot_testing.plugin import ForbiddenSideEffect, _checks_rules, missing_parents
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    ("test_source", "expected"),
    [
        pytest.param(
            "def test_value_valid_twice():\n    assert 1\n    assert 2\n",
            "exactly one assertion required (found 2)",
            id="two-asserts",
        ),
        pytest.param(
            "def test_value_valid_none():\n    x = 1\n",
            "exactly one assertion required (found 0)",
            id="no-assert",
        ),
        pytest.param(
            "def test_value_valid_loop():\n    for x in [1]:\n        assert x\n",
            "no branching or loops in tests",
            id="for-loop",
        ),
        pytest.param(
            "def test_value_valid_branch():\n    if True:\n        assert 1\n",
            "no branching or loops in tests",
            id="if",
        ),
        pytest.param("def test_foo():\n    assert 1\n", "test name must match", id="bad-name"),
        pytest.param(
            "class TestValue:\n    def test_value_valid_in_class(self):\n        assert 1\n",
            "test classes are forbidden",
            id="class",
        ),
        pytest.param(
            "def assert_ok(x):\n    return x\n\ndef test_value_valid_helper():\n    assert_ok(1)\n",
            "assertion helper assert_ok() is forbidden",
            id="assertion-helper",
        ),
        pytest.param(
            "import pytest\n\n@pytest.fixture\ndef value():\n    return 1\n\n"
            "def test_value_valid_is_one(value):\n    assert value\n",
            "value: fixtures belong in tests/conftest.py",
            id="fixture-in-test-file",
        ),
    ],
)
def test_pytest_collection_modifyitems_invalid_reports_rule(strict_project, test_source, expected) -> None:
    strict_project.makefile(".py", **{"pkg/tests/test_mod": test_source})

    result = strict_project.runpytest()

    assert compare("in", expected, result.stdout.str())


@pytest.mark.parametrize(
    "test_source",
    [
        pytest.param(
            "from utils.utils_for_unit_tests import compare\n\n"
            "def test_value_valid_is_one():\n    assert compare('eq', 1, 1)\n",
            id="compare",
        ),
        pytest.param(
            "import pytest\n\ndef test_value_valid_raises():\n    with pytest.raises(ValueError):\n        int('x')\n",
            id="raises",
        ),
        pytest.param(
            "from unittest.mock import Mock\n\n"
            "def test_value_valid_called():\n    m = Mock()\n    m(1)\n    m.assert_called_once_with(1)\n",
            id="mock-assert",
        ),
        pytest.param(
            "import pytest\n\n@pytest.mark.parametrize('x', [1, 2])\ndef test_value_valid_rows(x):\n    assert x\n",
            id="parametrized",
        ),
        pytest.param("from pkg.mod import generated as test_value_valid_generated\n", id="generated-elsewhere"),
    ],
)
def test_pytest_collection_modifyitems_valid_accepts_compliant_test(strict_project, test_source) -> None:
    strict_project.makefile(".py", **{"pkg/mod": "def generated():\n    assert 1\n    assert 2\n"})
    strict_project.makefile(".py", **{"pkg/tests/test_mod": test_source})

    result = strict_project.runpytest("-p", "no:randomly")

    assert compare("eq", result.ret, pytest.ExitCode.OK)


@pytest.mark.parametrize(
    "pending",
    [pytest.param("pkg/mod.py", id="module"), pytest.param("pkg/tests/test_mod.py", id="test-file")],
)
def test_pytest_collection_modifyitems_valid_exempts_pending_entries(strict_project, pending) -> None:
    strict_project.makefile(".py", **{"pkg/tests/test_mod": "def test_foo():\n    assert 1\n    assert 2\n"})
    strict_project.makefile(".txt", **{".pending-tests": f"# header\n{pending}\n"})

    result = strict_project.runpytest()

    assert compare("eq", result.ret, pytest.ExitCode.OK)


def test_pytest_collection_modifyitems_invalid_rejects_missing_pending_entry(strict_project, compliant_test) -> None:
    strict_project.makefile(".py", **{"pkg/tests/test_mod": compliant_test})
    strict_project.makefile(".txt", **{".pending-tests": "pkg/gone.py\n"})

    result = strict_project.runpytest()

    assert compare("in", ".pending-tests.txt: pkg/gone.py: no such file", result.stdout.str())


def test_pytest_collection_modifyitems_invalid_rejects_unmapped_unit_test(strict_project, compliant_test) -> None:
    strict_project.makefile(".py", **{"pkg/tests/test_other": compliant_test})

    result = strict_project.runpytest()

    assert compare("in", "unit test file maps to no module (expected pkg/other.py)", result.stdout.str())


def test_pytest_collection_modifyitems_valid_deselects_integration_by_default(strict_project, compliant_test) -> None:
    strict_project.makefile(".py", **{"pkg/tests/integration/test_flow": compliant_test})

    result = strict_project.runpytest("-m", "not integration")

    assert compare("eq", result.parseoutcomes().get("deselected"), 1)


def test_kbot_testing_isolation_invalid_network_in_unit_test(strict_project) -> None:
    strict_project.makefile(
        ".py",
        **{
            "pkg/tests/test_mod": """
                import socket

                import pytest

                from kbot_testing.plugin import ForbiddenSideEffect

                def test_connection_invalid_forbidden():
                    with pytest.raises(ForbiddenSideEffect, match="socket.getaddrinfo is forbidden in unit tests"):
                        socket.create_connection(("example.com", 80))
            """
        },
    )

    result = strict_project.runpytest()

    assert compare("eq", result.ret, pytest.ExitCode.OK)


def test_kbot_testing_isolation_valid_restores_environment(strict_project) -> None:
    strict_project.makefile(
        ".py",
        **{
            "pkg/tests/test_mod": """
                import os

                from utils.utils_for_unit_tests import compare

                def test_environ_valid_set():
                    os.environ["KBOT_TESTING_LEAK"] = "1"
                    assert compare("eq", os.environ["KBOT_TESTING_LEAK"], "1")

                def test_environ_valid_unset_in_next_test():
                    assert compare("not_in", "KBOT_TESTING_LEAK", os.environ)
            """
        },
    )

    result = strict_project.runpytest("-p", "no:randomly")

    assert compare("eq", result.ret, pytest.ExitCode.OK)


@pytest.mark.parametrize(
    "call",
    [
        pytest.param(lambda: socket.getaddrinfo("localhost", 80), id="getaddrinfo"),
        pytest.param(lambda: socket.socket.connect(None, ("127.0.0.1", 9)), id="connect"),
        pytest.param(lambda: socket.socket.connect_ex(None, ("127.0.0.1", 9)), id="connect_ex"),
        pytest.param(lambda: subprocess.Popen(["sh", "-c", "true"]), id="popen"),
        pytest.param(lambda: subprocess.Popen("anything", shell=True), id="popen-shell"),
        pytest.param(lambda: os.system("true"), id="os-system"),
        pytest.param(lambda: psycopg.connect("dbname=x"), id="psycopg-connect"),
        pytest.param(lambda: psycopg.Connection.connect("dbname=x"), id="psycopg-connection"),
    ],
)
def test_kbot_testing_isolation_invalid_forbids_side_effect(call) -> None:
    with pytest.raises(ForbiddenSideEffect):
        call()


@pytest.mark.parametrize(
    ("args", "kwargs"),
    [
        pytest.param(["kbot-testing-no-such-program"], {}, id="not-on-path"),
        pytest.param(["./missing.sh"], {"cwd": "/"}, id="relative-to-cwd"),
        pytest.param("kbot-testing-no-such-program", {}, id="string-command"),
    ],
)
def test_kbot_testing_isolation_valid_missing_program_fails_like_popen(args, kwargs) -> None:
    with pytest.raises(FileNotFoundError):
        subprocess.Popen(args, **kwargs)  # noqa: S603


def test_forbiddensideeffect_valid_is_not_an_exception() -> None:
    assert compare("not", issubclass(ForbiddenSideEffect, Exception))


@pytest.mark.parametrize(
    ("installed", "expected"),
    [
        pytest.param({}, ["ghost", "kbot"], id="none-installed"),
        pytest.param({"kbot": "<product name='kbot'/>"}, ["ghost"], id="direct-installed"),
        pytest.param(
            {"kbot": "<product name='kbot'><parents><parent name='kbot_installer'/></parents></product>"},
            ["ghost", "kbot_installer"],
            id="transitive-missing",
        ),
        pytest.param(
            {
                "kbot": "<product name='kbot'><parents><parent name='ghost'/></parents></product>",
                "ghost": "<product name='ghost'/>",
            },
            [],
            id="all-installed-shared-parent",
        ),
    ],
)
def test_missing_parents_valid_walks_parent_tree(make_tree, installed, expected) -> None:
    root = make_tree(
        {
            "description.xml": "<product name='p'><parents><parent name='kbot'/><parent name='ghost'/></parents></product>",
            **{f"purelib/installer/{name}/description.xml": xml for name, xml in installed.items()},
        }
    )

    assert compare("eq", missing_parents(root / "description.xml", root / "purelib"), expected)


def test_pytest_sessionstart_invalid_exits_on_missing_parent(strict_project) -> None:
    strict_project.makefile(".xml", description="<product name='p'><parents><parent name='ghost'/></parents></product>")

    result = strict_project.runpytest()

    assert compare("eq", result.ret, pytest.ExitCode.USAGE_ERROR)


def test_pytest_sessionstart_invalid_names_missing_parent(strict_project) -> None:
    strict_project.makefile(".xml", description="<product name='p'><parents><parent name='ghost'/></parents></product>")

    result = strict_project.runpytest()

    assert compare("in", "missing parent products: ghost", result.stdout.str() + result.stdout.str())


def test_import_isolated_valid_imports_against_stubs(import_isolated, make_tree, monkeypatch) -> None:
    root = make_tree({"kbt_isolated_mod.py": "import kbt_stub_dep\nVALUE = kbt_stub_dep.VALUE\n"})
    monkeypatch.syspath_prepend(str(root))
    stub = types.ModuleType("kbt_stub_dep")
    stub.VALUE = 42

    module = import_isolated("kbt_isolated_mod", stubs={"kbt_stub_dep": stub})

    assert compare("eq", module.VALUE, 42)


def test_import_isolated_valid_restores_sys_modules_after_test(strict_project) -> None:
    strict_project.makefile(
        ".py",
        **{
            "pkg/tests/test_mod": """
                import sys
                import types
                import email.utils

                from utils.utils_for_unit_tests import compare

                ORIGINAL = email.utils

                def test_import_valid_fresh_module(import_isolated):
                    stub = types.ModuleType("kbt_stub")
                    assert compare("is_not", import_isolated("email.utils", stubs={"kbt_stub": stub}), ORIGINAL)

                def test_sys_modules_valid_original_restored():
                    assert compare("is", sys.modules["email.utils"], ORIGINAL)

                def test_parent_attribute_valid_original_restored():
                    assert compare("is", sys.modules["email"].utils, ORIGINAL)

                def test_stub_valid_removed():
                    assert compare("not_in", "kbt_stub", sys.modules)
            """
        },
    )

    result = strict_project.runpytest("-p", "no:randomly")

    result.assert_outcomes(passed=4)


def test_import_isolated_valid_drops_new_modules_after_test(strict_project) -> None:
    strict_project.makefile(".py", **{"pkg/fresh": "VALUE = 1\n"})
    strict_project.makefile(
        ".py",
        **{
            "pkg/tests/test_mod": """
                import sys

                from utils.utils_for_unit_tests import compare

                def test_import_valid_new_module(import_isolated):
                    assert compare("eq", import_isolated("pkg.fresh").VALUE, 1)

                def test_sys_modules_valid_new_module_dropped():
                    assert compare("not_in", "pkg.fresh", sys.modules)
            """
        },
    )

    result = strict_project.runpytest("-p", "no:randomly")

    result.assert_outcomes(passed=2)


def test_pytest_configure_valid_registers_integration_marker(pytestconfig) -> None:
    assert compare("in", "integration", "\n".join(pytestconfig.getini("markers")))


def test_forbiddensideeffect_valid_message_points_to_integration() -> None:
    assert compare("in", "move the test under tests/integration/", str(ForbiddenSideEffect("x")))


@pytest.mark.parametrize(
    ("config", "expected"),
    [
        pytest.param(types.SimpleNamespace(), True, id="no-xdist"),
        pytest.param(types.SimpleNamespace(workerinput={"workerid": "gw0"}), True, id="first-worker"),
        pytest.param(types.SimpleNamespace(workerinput={"workerid": "gw1"}), False, id="other-worker"),
    ],
)
def test_checks_rules_valid_only_one_process_checks(config, expected) -> None:
    assert compare("is", _checks_rules(config), expected)
