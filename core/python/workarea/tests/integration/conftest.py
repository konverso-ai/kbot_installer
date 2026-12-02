"""Fixtures for the workarea integration tests (real filesystem, real default rules)."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from workarea.rules_config import load_default_rules
from workarea.utils import apply_rules


def _apply(product_root: Path, work_root: Path, variables: dict[str, str] | None = None) -> None:
    apply_rules(
        product_root=product_root,
        work_root=work_root,
        rules=load_default_rules(),
        runtime_variables=variables or {},
    )


@pytest.fixture
def entry_point_layout(tmp_path: Path) -> SimpleNamespace:
    """Lay out a product with Bot.py and the three entry-point scripts.

    Replaces: nothing.
    Kind: fake.
    Behaviour: applies the real default rules once; ``reapply`` applies them again.
    Not exercised: other product folders.
    Scope: function (files live under tmp_path).

    Returns:
        Namespace with ``work`` (work core/python dir), ``source`` (RunBot.py source) and ``reapply``.

    """
    product = tmp_path / "product"
    core_python = product / "core" / "python"
    core_python.mkdir(parents=True)
    (core_python / "Bot.py").write_text("# regular module\n")
    for name in ("RunBot.py", "Learn.py", "Load.py"):
        (core_python / name).write_text(f"# {name} entry point\n")
    work = tmp_path / "work"
    _apply(product, work)
    return SimpleNamespace(
        work=work / "core" / "python",
        source=core_python / "RunBot.py",
        reapply=lambda: _apply(product, work),
    )


@pytest.fixture
def rc_kbot_layout(tmp_path: Path) -> SimpleNamespace:
    """Lay out a product with a placeholder-bearing ``bin/rc/kbot``.

    Replaces: nothing.
    Kind: fake.
    Behaviour: applies the real default rules once with HOME/USER variables.
    Not exercised: other product folders.
    Scope: function (files live under tmp_path).

    Returns:
        Namespace with ``target``, ``source`` and ``reapply``.

    """
    product = tmp_path / "product"
    (product / "bin" / "rc").mkdir(parents=True)
    source = product / "bin" / "rc" / "kbot"
    source.write_text("home=__KBOT_HOME__ user=__KBOT_USER__\n")
    work = tmp_path / "work"
    variables = {"__KBOT_HOME__": "/work", "__KBOT_USER__": "bob"}
    _apply(product, work, variables)
    return SimpleNamespace(
        target=work / "bin" / "rc" / "kbot",
        source=source,
        reapply=lambda: _apply(product, work, variables),
    )


@pytest.fixture
def conf_layout(tmp_path: Path) -> SimpleNamespace:
    """Lay out a product ``conf`` folder with a license key and other entries.

    Replaces: nothing.
    Kind: fake.
    Behaviour: applies the real default rules once.
    Not exercised: other product folders.
    Scope: function (files live under tmp_path).

    Returns:
        Namespace with ``work`` and ``conf`` (the product conf directory).

    """
    conf = tmp_path / "product" / "conf"
    (conf / "classifiers").mkdir(parents=True)
    (conf / "classifiers" / "c.json").write_text("{}\n")
    (conf / "license.key").write_text("key\n")
    (conf / "kbot.conf").write_text("# product conf\n")
    work = tmp_path / "work"
    _apply(tmp_path / "product", work)
    return SimpleNamespace(work=work, conf=conf)


@pytest.fixture
def ui_layout(tmp_path: Path) -> SimpleNamespace:
    """Lay out a product web UI, then rebuild it and lay it out again.

    Replaces: nothing.
    Kind: fake.
    Behaviour: first build ``main-OLD.js`` / label ``old``, then ``main-NEW.js`` / label ``new``,
        applying the real default rules after each build.
    Not exercised: other product folders.
    Scope: function (files live under tmp_path).

    Returns:
        Namespace with ``browser`` (product bundle dir) and ``work_web``.

    """
    product = tmp_path / "product"
    web = product / "ui" / "web"
    browser = web / "client" / "browser"
    browser.mkdir(parents=True)
    (web / "templates").mkdir()
    (web / "locales").mkdir()
    work = tmp_path / "work"

    for bundle, label in (("main-OLD.js", "old"), ("main-NEW.js", "new")):
        for chunk in browser.iterdir():
            chunk.unlink()
        (browser / bundle).write_text(f"// {bundle}\n")
        (web / "client.tmpl.html").write_text(f'<script src="client/browser/{bundle}"></script>\n')
        (web / "templates" / "ui.main.html").write_text(f'<script src="client/browser/{bundle}"></script>\n')
        (web / "locales" / "en.json").write_text(json.dumps({"label": label}))
        _apply(product, work)
    return SimpleNamespace(browser=browser, work_web=work / "ui" / "web")
