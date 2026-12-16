"""PO sheet KBOT-INST-01 — Product download and listing: steps used by this sheet only."""

from pathlib import Path

from dulwich.repo import Repo
from pytest_bdd import given, scenarios, then

from cli import commands
from cli.tests.integration.bdd.environment import Environment
from cli.tests.integration.bdd.fakes import product_xml
from cli.tests.integration.bdd.steps_common import step
from utils.product.product import Product

scenarios("features/KBOT-INST-01.feature")


@given(step('the command "{command}" fails outside its own error handling with "{message}"'))
def command_fails(env: Environment, command: str, message: str) -> None:
    """Make a command raise an error its own try/except never sees."""

    def fail(**_: object) -> None:
        """Raise the unexpected error."""
        raise RuntimeError(message)

    env.monkeypatch.setattr(commands.cli.commands[command], "callback", fail)


@given(step('reading the directory "{path}" fails with "{message}"'))
def unreadable_directory(env: Environment, path: str, message: str) -> None:
    """Make listing a directory fail, whoever runs the tests (root ignores file modes)."""
    target = env.path(path)
    target.mkdir(parents=True, exist_ok=True)
    iterdir = Path.iterdir

    def failing_iterdir(self: Path) -> object:
        """Fail on the target directory only."""
        if self == target:
            raise PermissionError(13, message, str(self))
        return iterdir(self)

    env.monkeypatch.setattr(Path, "iterdir", failing_iterdir)


@then(step('the output is the same as for "{cmdline}"'))
def same_output(env: Environment, cmdline: str) -> None:
    """Run another command line and compare both outputs and exit codes, keeping the first result."""
    first = env.result
    assert first is not None
    other = env.run(cmdline)
    env.result = first
    assert (other.output, other.exit_code) == (first.output, first.exit_code)


@given(step('the product "{name}" in "{directory}" declares version "{version}"'))
def declared_version(env: Environment, name: str, directory: str, version: str) -> None:
    """Rewrite a product's description.xml with a version, keeping its type and parents."""
    description = env.path(directory) / name / "description.xml"
    product = Product.from_xml_file(description)
    description.write_text(product_xml(name, product.type, product.parent_names, version), encoding="utf-8")


@then(step('the output contains "{text}" followed by the head commit of "{path}"'))
def output_with_head_commit(env: Environment, text: str, path: str) -> None:
    """Check the output holds text followed by the first 10 characters of a working copy's HEAD."""
    assert env.result is not None
    with Repo(str(env.path(path))) as repo:
        expected = text + repo.head().decode()[:10]
    assert expected in env.result.output, env.result.output
