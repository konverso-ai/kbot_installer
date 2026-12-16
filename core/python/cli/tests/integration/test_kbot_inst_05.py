"""PO sheet KBOT-INST-05 — Database objects loading and training: steps used by this sheet only."""


import pytest
from pytest_bdd import given, scenarios, then

from cli.tests.integration.bdd.environment import Environment
from cli.tests.integration.bdd.steps_common import step

scenarios("features/KBOT-INST-05.feature")

pytestmark = pytest.mark.usefixtures('workarea_scripts')


@given(step('the program "{program}" prints "{text}"'))
def program_prints(env: Environment, program: str, text: str) -> None:
    """Make a program (basename, optionally with its first arguments) print a line on its standard output."""
    env.procs.on(program, stdout=f"{text}\n")


@then(step('the only command run is "{argv}"'))
def only_command_run(env: Environment, argv: str) -> None:
    """Check exactly one process ran, with exactly this command line."""
    assert env.procs.calls == [argv.split()], env.procs.calls
