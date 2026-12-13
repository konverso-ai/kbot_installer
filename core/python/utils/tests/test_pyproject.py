"""Tests for utils.pyproject module."""

from pathlib import Path

import pytest

from utils.pyproject import (
    ForceInclude,
    Project,
    PyProject,
    ToolKbot,
    UvIndex,
    WheelTarget,
)
from utils.utils_for_unit_tests import compare


@pytest.mark.parametrize(
    ("attribute", "expected"),
    [
        ("conf", "installer/jira/conf"),
        ("description_xml", "installer/jira/description.xml"),
        ("pyproject_toml", "installer/jira/pyproject.toml"),
    ],
)
def test_forceinclude_valid_builds_installer_paths(attribute: str, expected: str) -> None:
    assert compare("eq", getattr(ForceInclude.for_project("jira"), attribute), expected)


@pytest.mark.parametrize("fragment", ['name = "jira"', "[tool.kbot]"])
def test_pyproject_valid_template_serializes_toml(fragment: str) -> None:
    pyproject = PyProject.template(
        project=Project(name="jira", version="2025.01"),
        kbot=ToolKbot(doc=["readme"], categories=["itsm"]),
    )
    assert compare("in", fragment, pyproject.to_toml())


def test_pyproject_valid_write_creates_file(tmp_path: Path) -> None:
    pyproject = PyProject.template(
        project=Project(name="jira", version="2025.01"),
        kbot=ToolKbot(doc=["readme"], categories=["itsm"]),
    )
    destination = tmp_path / "pyproject.toml"
    pyproject.write(str(destination))
    assert compare("eq", destination.exists(), True)


def test_pyproject_valid_write_persists_content(tmp_path: Path) -> None:
    pyproject = PyProject.template(
        project=Project(name="jira", version="2025.01"),
        kbot=ToolKbot(doc=["readme"], categories=["itsm"]),
    )
    destination = tmp_path / "pyproject.toml"
    pyproject.write(str(destination))
    assert compare("in", "jira", destination.read_text(encoding="utf-8"))


def test_pyproject_valid_template_uses_given_wheel_target() -> None:
    wheel = WheelTarget(packages=["custom"], force_include=ForceInclude.for_project("x"))
    pyproject = PyProject.template(
        project=Project(name="jira", version="1"),
        kbot=ToolKbot(doc=[], categories=[]),
        wheel=wheel,
    )
    assert compare("eq", pyproject.tool.hatch.build.targets.wheel.packages, ["custom"])


def test_pyproject_valid_template_rederives_force_include_from_project_name() -> None:
    wheel = WheelTarget(force_include=ForceInclude.for_project("x"))
    pyproject = PyProject.template(
        project=Project(name="jira", version="1"),
        kbot=ToolKbot(doc=[], categories=[]),
        wheel=wheel,
    )
    assert compare(
        "eq",
        pyproject.tool.hatch.build.targets.wheel.force_include.conf,
        "installer/jira/conf",
    )


def test_pyproject_valid_template_uses_given_uv_indexes() -> None:
    pyproject = PyProject.template(
        project=Project(name="jira", version="1"),
        kbot=ToolKbot(doc=[], categories=[]),
        uv_indexes=[UvIndex(name="own", url="https://own")],
    )
    assert compare("eq", [i.name for i in pyproject.tool.uv.index], ["own"])


def test_pyproject_valid_template_defaults_to_konverso_uv_indexes() -> None:
    pyproject = PyProject.template(
        project=Project(name="jira", version="1"),
        kbot=ToolKbot(doc=[], categories=[]),
    )
    assert compare(
        "eq",
        [i.name for i in pyproject.tool.uv.index],
        ["konverso-aws-private", "konverso-aws-pypi-proxy"],
    )


def test_pyproject_valid_to_toml_serializes_dev_group_as_inline_tables() -> None:
    pyproject = PyProject.template(
        project=Project(name="jira", version="1"),
        kbot=ToolKbot(doc=[], categories=[]),
    )
    assert compare("in", '{include-group = "lint"}', pyproject.to_toml())


def test_pyproject_valid_to_toml_uses_aliases() -> None:
    pyproject = PyProject.template(
        project=Project(name="jira", version="1"),
        kbot=ToolKbot(doc=[], categories=[]),
    )
    assert compare("in", 'requires-python = ">=3.12, <3.13"', pyproject.to_toml())
