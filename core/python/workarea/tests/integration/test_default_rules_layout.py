"""Integration tests: the packaged default rules applied to a real filesystem."""

import json

import pytest
from utils.utils_for_unit_tests import compare


def test_applyrules_valid_links_regular_module(entry_point_layout) -> None:
    """It symlinks regular modules of core/python."""
    assert compare("eq", (entry_point_layout.work / "Bot.py").is_symlink(), True)


@pytest.mark.parametrize("name", ["RunBot.py", "Learn.py", "Load.py"])
def test_applyrules_valid_entry_points_are_real_copies(entry_point_layout, name) -> None:
    """It lays out entry-point scripts as real files, not symlinks."""
    target = entry_point_layout.work / name

    assert compare("eq", target.is_file() and not target.is_symlink(), True)


def test_applyrules_valid_entry_point_copy_follows_product_changes(entry_point_layout) -> None:
    """It refreshes an outdated entry-point copy when re-applied."""
    entry_point_layout.source.write_text("# new\n")

    entry_point_layout.reapply()

    assert compare("eq", (entry_point_layout.work / "RunBot.py").read_text(), "# new\n")


def test_applyrules_valid_entry_point_stays_a_copy_after_reapply(entry_point_layout) -> None:
    """It keeps the refreshed entry point a regular file."""
    entry_point_layout.reapply()

    assert compare("eq", (entry_point_layout.work / "RunBot.py").is_symlink(), False)


def test_applyrules_valid_rc_kbot_is_rendered_copy(rc_kbot_layout) -> None:
    """It renders placeholders in bin/rc/kbot."""
    assert compare("eq", rc_kbot_layout.target.read_text(), "home=/work user=bob\n")


def test_applyrules_valid_rc_kbot_is_not_a_symlink(rc_kbot_layout) -> None:
    """It copies bin/rc/kbot instead of linking it."""
    assert compare("eq", rc_kbot_layout.target.is_symlink(), False)


def test_applyrules_valid_rc_kbot_follows_product_changes(rc_kbot_layout) -> None:
    """It re-renders bin/rc/kbot when the product changes."""
    rc_kbot_layout.source.write_text("v2 home=__KBOT_HOME__\n")

    rc_kbot_layout.reapply()

    assert compare("eq", rc_kbot_layout.target.read_text(), "v2 home=/work\n")


def test_applyrules_valid_license_key_is_linked_into_var(conf_layout) -> None:
    """It exposes conf/license.key as a symlink in var/."""
    assert compare("eq", (conf_layout.work / "var" / "license.key").is_symlink(), True)


def test_applyrules_valid_license_key_points_to_product_conf(conf_layout) -> None:
    """It links var/license.key to the product's license key."""
    link = conf_layout.work / "var" / "license.key"

    assert compare("eq", link.resolve(), (conf_layout.conf / "license.key").resolve())


@pytest.mark.parametrize("relative", ["conf", "var/kbot.conf", "var/classifiers"])
def test_applyrules_valid_other_conf_entries_not_laid_out(conf_layout, relative) -> None:
    """It lays out no other conf entry."""
    assert compare("eq", (conf_layout.work / relative).exists(), False)


def test_applyrules_valid_ui_bundle_is_linked(ui_layout) -> None:
    """It links the new UI bundle into the workarea."""
    assert compare("eq", (ui_layout.work_web / "client" / "browser" / "main-NEW.js").is_symlink(), True)


@pytest.mark.parametrize("relative", ["client.tmpl.html", "templates/ui.main.html"])
def test_applyrules_valid_ui_templates_follow_the_new_bundle(ui_layout, relative) -> None:
    """It refreshes UI templates so they load the new bundle."""
    assert compare("in", "main-NEW.js", (ui_layout.work_web / relative).read_text())


@pytest.mark.parametrize("relative", ["client.tmpl.html", "templates/ui.main.html"])
def test_applyrules_valid_ui_templates_are_real_copies(ui_layout, relative) -> None:
    """It copies UI templates instead of linking them."""
    assert compare("eq", (ui_layout.work_web / relative).is_symlink(), False)


def test_applyrules_valid_ui_locales_follow_product_builds(ui_layout) -> None:
    """It refreshes locale files on rebuild."""
    assert compare("eq", json.loads((ui_layout.work_web / "locales" / "en.json").read_text()), {"label": "new"})
