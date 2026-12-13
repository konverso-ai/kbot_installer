"""Shared fixtures for the installer_support unit tests."""

import io
import subprocess
import tarfile
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any
from unittest.mock import NonCallableMagicMock, create_autospec

import httpx
import pytest
from pytest_mock import MockerFixture

from installer_support.installation_table import InstallationTable


# --- shared ---
@pytest.fixture
def make_product_dir() -> Callable[..., Path]:
    """Return a factory writing a product folder (description.xml, optional requirements.txt).

    Replaces: nothing.
    Kind: data.
    Behaviour: ``make_product_dir(installer_dir, name, type_="solution", with_requirements=False)``
        creates ``<installer_dir>/<name>/description.xml`` and returns the product folder.
    Not exercised: parsing of description.xml by the product model.
    Scope: function (writes under the test's own tmp_path).
    """

    def _make(
        installer_dir: Path,
        name: str,
        *,
        type_: str = "solution",
        with_requirements: bool = False,
    ) -> Path:
        product_dir = installer_dir / name
        product_dir.mkdir(parents=True, exist_ok=True)
        (product_dir / "description.xml").write_text(f'<product name="{name}" type="{type_}"/>', encoding="utf-8")
        if with_requirements:
            (product_dir / "requirements.txt").write_text("some-package==1.0\n", encoding="utf-8")
        return product_dir

    return _make


@pytest.fixture
def make_completed_process() -> Callable[[int], subprocess.CompletedProcess[str]]:
    """Return a factory of finished subprocess results.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``make_completed_process(returncode, stdout="", stderr="")`` builds a
        ``subprocess.CompletedProcess`` with those values.
    Not exercised: running a real process.
    Scope: function.
    """

    def _make(returncode: int, stdout: str = "", stderr: str = "") -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args=[], returncode=returncode, stdout=stdout, stderr=stderr)

    return _make


# --- kbot_commands ---
@pytest.fixture
def mock_kbot_commands_run(mocker: MockerFixture, make_completed_process: Callable[..., Any]) -> Any:
    """Provide a mock of ``subprocess.run`` as used by ``installer_support.kbot_commands``.

    Replaces: installer_support.kbot_commands.subprocess.run.
    Kind: mock.
    Behaviour: returns a successful ``CompletedProcess`` (exit status 0) unless the test overrides
        ``return_value``.
    Not exercised: the real workarea scripts and their exit statuses.
    Scope: function.
    """
    mock_run = mocker.patch("installer_support.kbot_commands.subprocess.run", autospec=True)
    mock_run.return_value = make_completed_process(0)
    return mock_run


# --- python_requirements ---
@pytest.fixture
def mock_python_requirements_run(mocker: MockerFixture, make_completed_process: Callable[..., Any]) -> Any:
    """Provide a mock of ``subprocess.run`` as used by ``installer_support.python_requirements``.

    Replaces: installer_support.python_requirements.subprocess.run.
    Kind: mock.
    Behaviour: returns a successful ``CompletedProcess`` (exit status 0) unless the test overrides
        ``return_value``.
    Not exercised: the real ``pip3.sh`` wrapper.
    Scope: function.
    """
    mock_run = mocker.patch("installer_support.python_requirements.subprocess.run", autospec=True)
    mock_run.return_value = make_completed_process(0)
    return mock_run


@pytest.fixture
def stub_site_packages(mocker: MockerFixture, tmp_path: Path) -> Any:
    """Provide a stub of ``resolve_site_packages_dir`` as used by ``installer_support.python_requirements``.

    Replaces: installer_support.python_requirements.resolve_site_packages_dir.
    Kind: stub.
    Behaviour: returns an existing ``site-packages`` folder under tmp_path unless the test overrides
        ``return_value``.
    Not exercised: parsing of ``3rdparty/versions.env``.
    Scope: function.
    """
    site_packages = tmp_path / "site-packages"
    site_packages.mkdir()
    return mocker.patch(
        "installer_support.python_requirements.resolve_site_packages_dir", autospec=True, return_value=site_packages
    )


@pytest.fixture
def make_pip3() -> Callable[[Path], Path]:
    """Return a factory writing the ``kbot/bin/pip3.sh`` wrapper of an installer directory.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``make_pip3(installer_dir)`` writes a stand-in script and returns its path.
    Not exercised: the content of the real wrapper.
    Scope: function.
    """

    def _make(installer_dir: Path) -> Path:
        pip3 = installer_dir / "kbot" / "bin" / "pip3.sh"
        pip3.parent.mkdir(parents=True, exist_ok=True)
        pip3.write_text("#!/bin/sh\n", encoding="utf-8")
        return pip3

    return _make


@pytest.fixture
def stub_installer_service(mocker: MockerFixture) -> Any:
    """Provide a stub of ``InstallerService`` as used by ``installer_support.python_requirements``.

    Replaces: installer_support.python_requirements.InstallerService.
    Kind: stub.
    Behaviour: ``load_products_from_disk()`` returns an empty list unless the test overrides it.
    Not exercised: reading products from disk.
    Scope: function.
    """
    service_cls = mocker.patch("installer_support.python_requirements.InstallerService", autospec=True)
    service_cls.return_value.load_products_from_disk.return_value = []
    return service_cls


@pytest.fixture
def make_stub_product() -> Callable[..., NonCallableMagicMock]:
    """Return a factory of duck-typed product stubs.

    Replaces: nothing.
    Kind: stub.
    Behaviour: ``make_stub_product(name, type_="solution", parent_names=())`` returns an object exposing
        ``name``, ``type`` and ``parent_names``.
    Not exercised: the real ``Product`` model.
    Scope: function.
    """

    def _make(name: str, type_: str = "solution", parent_names: tuple[str, ...] = ()) -> NonCallableMagicMock:
        product = NonCallableMagicMock(spec_set=["name", "type", "parent_names"])
        product.name = name
        product.type = type_
        product.parent_names = list(parent_names)
        return product

    return _make


# --- installer_service ---
@pytest.fixture
def mock_installation_table_cls(mocker: MockerFixture) -> Any:
    """Provide a mock of ``InstallationTable`` as used by ``installer_support.installer_service``.

    Replaces: installer_support.installer_service.InstallationTable.
    Kind: mock.
    Behaviour: instantiation returns an autospecced ``InstallationTable`` instance.
    Not exercised: the table rendering.
    Scope: function.
    """
    return mocker.patch("installer_support.installer_service.InstallationTable", autospec=True)


@pytest.fixture
def mock_product_cls(mocker: MockerFixture) -> Any:
    """Provide a mock of ``Product`` as used by ``installer_support.installer_service``.

    Replaces: installer_support.installer_service.Product.
    Kind: mock.
    Behaviour: ``from_xml_file``, ``from_json_file`` and ``merge`` return autospecced results
        unless the test overrides them.
    Not exercised: parsing of description.xml / description.json.
    Scope: function.
    """
    return mocker.patch("installer_support.installer_service.Product", autospec=True)


@pytest.fixture
def mock_dependency_graph_cls(mocker: MockerFixture) -> Any:
    """Provide a mock of ``DependencyGraph`` as used by ``installer_support.installer_service``.

    Replaces: installer_support.installer_service.DependencyGraph.
    Kind: mock.
    Behaviour: instantiation returns an autospecced ``DependencyGraph`` instance.
    Not exercised: dependency resolution.
    Scope: function.
    """
    return mocker.patch("installer_support.installer_service.DependencyGraph", autospec=True)


@pytest.fixture
def mock_renderer_cls(mocker: MockerFixture) -> Any:
    """Provide a mock of ``DependencyTreeRenderer`` as used by ``installer_support.installer_service``.

    Replaces: installer_support.installer_service.DependencyTreeRenderer.
    Kind: mock.
    Behaviour: ``render_uv_tree_style`` returns ``"<tree>"``.
    Not exercised: the tree rendering.
    Scope: function.
    """
    renderer_cls = mocker.patch("installer_support.installer_service.DependencyTreeRenderer", autospec=True)
    renderer_cls.return_value.render_uv_tree_style.return_value = "<tree>"
    return renderer_cls


# --- installation_table ---
@pytest.fixture
def mock_console_cls(mocker: MockerFixture) -> Any:
    """Provide a mock of rich's ``Console`` as used by ``installer_support.installation_table``.

    Replaces: installer_support.installation_table.Console.
    Kind: mock.
    Behaviour: instantiation returns an autospecced ``Console`` instance whose ``print`` records its calls.
    Not exercised: the terminal output of rich.
    Scope: function.
    """
    return mocker.patch("installer_support.installation_table.Console", autospec=True)


@pytest.fixture
def mock_table_cls(mocker: MockerFixture) -> Any:
    """Provide a mock of rich's ``Table`` as used by ``installer_support.installation_table``.

    Replaces: installer_support.installation_table.Table.
    Kind: mock.
    Behaviour: instantiation returns an autospecced ``Table`` instance recording ``add_column``/``add_row``.
    Not exercised: the rendering of the table.
    Scope: function.
    """
    return mocker.patch("installer_support.installation_table.Table", autospec=True)


# --- installer_utils ---
@pytest.fixture
def make_tar_gz() -> Callable[[Mapping[str, bytes]], bytes]:
    """Return a factory of in-memory ``.tar.gz`` archives.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``make_tar_gz({"a.txt": b"x"})`` returns the bytes of an archive holding those files.
    Not exercised: archives with links or special members.
    Scope: function.
    """

    def _make(files: Mapping[str, bytes]) -> bytes:
        data = io.BytesIO()
        with tarfile.open(fileobj=data, mode="w:gz") as tar:
            for name, content in files.items():
                info = tarfile.TarInfo(name=name)
                info.size = len(content)
                tar.addfile(info, io.BytesIO(content))
        return data.getvalue()

    return _make


@pytest.fixture
def mock_httpx_stream(mocker: MockerFixture) -> Any:
    """Provide a mock of ``httpx.stream`` serving an in-memory response.

    Replaces: httpx.stream.
    Kind: mock.
    Behaviour: ``mock_httpx_stream.response`` is the autospecced response yielded by the context manager;
        its ``raise_for_status`` does nothing and ``iter_bytes`` yields no chunk unless the test sets
        ``response.iter_bytes.return_value``.
    Not exercised: the network and HTTP error mapping.
    Scope: function.
    """
    stream = mocker.patch("httpx.stream", autospec=True)
    response = create_autospec(httpx.Response, instance=True, spec_set=True)
    response.iter_bytes.return_value = iter(())
    stream.return_value.__enter__.return_value = response
    stream.return_value.__exit__.return_value = None
    stream.response = response
    return stream


@pytest.fixture
def isolated_tempdir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Point ``tempfile`` at a dedicated folder of the test's tmp_path.

    Replaces: tempfile.tempdir.
    Kind: data.
    Behaviour: temporary files created by the code under test land in the returned folder.
    Not exercised: the system temporary directory.
    Scope: function.
    """
    folder = tmp_path / "system_tmp"
    folder.mkdir()
    monkeypatch.setattr("tempfile.tempdir", str(folder))
    return folder


@pytest.fixture
def make_dest_path(tmp_path: Path) -> Callable[[str], tuple[Path, Path]]:
    """Return a factory of ``(source, destination)`` pairs in a given symlink state.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``make_dest_path(kind)`` creates a source file and a destination that is ``missing``,
        a ``file``, a ``correct`` symlink, a ``wrong`` symlink or a ``broken`` symlink.
    Not exercised: symlinks across file systems.
    Scope: function.
    """

    def _make(kind: str) -> tuple[Path, Path]:
        source = tmp_path / "src" / "f.txt"
        source.parent.mkdir()
        source.write_text("x", encoding="utf-8")
        dest_dir = tmp_path / "dest"
        dest_dir.mkdir()
        dest = dest_dir / "f.txt"
        if kind == "file":
            dest.write_text("old", encoding="utf-8")
        elif kind == "correct":
            dest.symlink_to("../src/f.txt")
        elif kind == "wrong":
            (tmp_path / "other.txt").write_text("o", encoding="utf-8")
            dest.symlink_to("../other.txt")
        elif kind == "broken":
            dest.symlink_to("../missing.txt")
        return source, dest

    return _make


# --- thirdparty_env ---
@pytest.fixture
def write_versions_env() -> Callable[..., Path]:
    """Return a factory writing ``<installer>/3rdparty/versions.env``.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``write_versions_env(installer_path, content=<default>)`` writes the file (default: a
        realistic ``versions.env`` defining PYTHON_DIR, PG_DIR and SSL_DIR; ``None`` writes no file) and
        returns the 3rdparty folder.
    Not exercised: the real 3rdparty product.
    Scope: function.
    """
    default = (
        "# A comment line\n"
        "PYTHON_VERSION=3.10.15\n"
        "PG_VERSION=11.5\n"
        "SSL_VERSION=3.6.2\n"
        "\n"
        "THIRDPARTY_PATH=${THIRDPARTY_HOME}\n"
        "\n"
        "PYTHON_DIR=${THIRDPARTY_PATH}/Python-${PYTHON_VERSION}\n"
        "PG_DIR=${THIRDPARTY_PATH}/postgresql-${PG_VERSION}\n"
        "SSL_DIR=${THIRDPARTY_PATH}/openssl-${SSL_VERSION}\n"
    )

    def _write(installer_path: Path, content: str | None = default) -> Path:
        thirdparty = installer_path / "3rdparty"
        thirdparty.mkdir(parents=True, exist_ok=True)
        if content is not None:
            (thirdparty / "versions.env").write_text(content, encoding="utf-8")
        return thirdparty

    return _write


# --- logging_config ---
@pytest.fixture
def isolated_logging(mocker: MockerFixture) -> Any:
    """Isolate the global logging state touched by ``installer_support.logging_config.setup_logging``.

    Replaces: logging.basicConfig, logging.config.fileConfig (both recorded, not executed).
    Kind: mock.
    Behaviour: exposes ``basic_config`` and ``file_config`` mocks; after the test the ``azure`` logger level and
        the formatter of every installed handler are restored.
    Not exercised: the real logging configuration file loading.
    Scope: function.
    """
    import logging
    import logging.config
    from types import SimpleNamespace

    azure_level = logging.getLogger("azure").level
    loggers = [logging.root, *(lg for lg in logging.Logger.manager.loggerDict.values() if isinstance(lg, logging.Logger))]
    formatters = [(h, h.formatter) for lg in loggers for h in lg.handlers]
    state = SimpleNamespace(
        basic_config=mocker.patch("logging.basicConfig", autospec=True),
        file_config=mocker.patch("logging.config.fileConfig", autospec=True),
    )
    yield state
    logging.getLogger("azure").setLevel(azure_level)
    for handler, formatter in formatters:
        handler.setFormatter(formatter)


@pytest.fixture
def make_installer_dir(tmp_path: Path) -> Callable[..., Path]:
    """Return a factory creating an installer directory holding product folders.

    Replaces: nothing.
    Kind: data.
    Behaviour: ``make_installer_dir(*names, with_json=(), without_xml=())`` creates a folder per name with a
        ``description.xml`` (and a ``description.json`` for the names in ``with_json``); names in
        ``without_xml`` get no description; a plain file ``readme`` is always added.
    Not exercised: the content of the description files.
    Scope: function.
    """

    def _make(*names: str, with_json: tuple[str, ...] = (), without_xml: tuple[str, ...] = ()) -> Path:
        for name in names:
            folder = tmp_path / name
            folder.mkdir()
            if name not in without_xml:
                (folder / "description.xml").write_text("<product/>", encoding="utf-8")
            if name in with_json:
                (folder / "description.json").write_text("{}", encoding="utf-8")
        (tmp_path / "readme").write_text("not a product", encoding="utf-8")
        return tmp_path

    return _make


@pytest.fixture
def table(mock_console_cls: Any) -> InstallationTable:
    """Provide an ``InstallationTable`` writing to a mocked console.

    Replaces: installer_support.installation_table.Console.
    Kind: mock.
    Behaviour: a default table (not verbose, no ``show_unchanged``) whose ``console`` is autospecced.
    Not exercised: the terminal output of rich.
    Scope: function.
    """
    return InstallationTable()



@pytest.fixture
def printed_lines(mock_console_cls: Any) -> list[str]:
    """Provide the lines printed by a verbose table fed with long names and every kind of icon.

    Replaces: installer_support.installation_table.Console.
    Kind: mock.
    Behaviour: four rows (kept, skipped, success, error) are completed after ``fit_product_names``.
    Not exercised: the terminal output of rich.
    Scope: function.
    """
    table = InstallationTable(verbose=True)
    long_name = "qa-ev-202503.customer-site.konverso.ai"
    table.fit_product_names(["kbot", long_name])
    table.complete_installation("kbot", "local", "kept", details="DETAILS")
    table.complete_installation(long_name, "bitbucket (cached)", "skipped", details="DETAILS")
    table.complete_installation("ithd", "storage", "success", details="DETAILS")
    table.complete_installation("gsuite", "storage", "error", error_message="DETAILS")
    return [c.args[0] for c in mock_console_cls.return_value.print.call_args_list]


@pytest.fixture
def make_source_tree(tmp_path: Path) -> Path:
    """Provide a source tree with ``a.py``, ``b.txt`` and ``sub/c.py`` and an empty destination path.

    Replaces: nothing.
    Kind: data.
    Behaviour: returns the source directory; the destination is ``tmp_path / "dest"`` (not created).
    Not exercised: symlinks inside the source tree.
    Scope: function.
    """
    src = tmp_path / "src"
    (src / "sub").mkdir(parents=True)
    for name in ("a.py", "b.txt", "sub/c.py"):
        (src / name).write_text(name, encoding="utf-8")
    return src
