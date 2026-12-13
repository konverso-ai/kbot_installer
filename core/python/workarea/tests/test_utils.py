"""Tests for workarea.utils module."""

import json
import os
from pathlib import Path
from unittest.mock import ANY, call

import pytest
from workarea import utils
from workarea.rule_action import RuleAction
from utils.utils_for_unit_tests import compare


def _write(path: Path, text: str = "") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _names(root: Path, paths) -> list[str]:
    return sorted(p.relative_to(root).as_posix() for p in paths)


# --- matches_pattern ---
@pytest.mark.parametrize(
    ("relative", "pattern", "expected"),
    [
        pytest.param("Bot.py", "**/*.py", True, id="globstar-top-level"),
        pytest.param("sub/Bot.py", "**/*.py", True, id="globstar-nested"),
        pytest.param("a/b/c/Bot.py", "**/*.py", True, id="globstar-deep"),
        pytest.param("Bot.pyc", "**/*.py", False, id="globstar-extension-mismatch"),
        pytest.param("a/b.py", "*.py", False, id="star-does-not-cross-slash"),
        pytest.param("b.py", "*.py", True, id="star-single-segment"),
        pytest.param("a/b.py", "a/*.py", True, id="literal-prefix"),
        pytest.param("a/b/c.py", "a/**", True, id="trailing-globstar"),
        pytest.param("a", "a/b", False, id="path-shorter-than-pattern"),
        pytest.param("a/b", "a", False, id="path-longer-than-pattern"),
        pytest.param("ab.py", "a?.py", True, id="question-mark"),
        pytest.param("x/core/y.py", "**/core/*.py", True, id="inner-globstar"),
    ],
)
def test_matchespattern_valid_matches_glob(relative, pattern, expected) -> None:
    """It matches a POSIX relative path against a glob where ** spans segments."""
    assert compare("eq", utils.matches_pattern(relative, pattern), expected)


# --- should_keep ---
@pytest.mark.parametrize(
    ("kwargs", "relative", "expected"),
    [
        pytest.param({}, "a.py", True, id="no-filters"),
        pytest.param({"includes": ["**/*.py"]}, "a.py", True, id="include-match"),
        pytest.param({"includes": ["**/*.py"]}, "a.txt", False, id="include-miss"),
        pytest.param({"excludes": ["**/*.pyc"]}, "a.pyc", False, id="exclude-match"),
        pytest.param({"excludes": ["**/*.pyc"]}, "a.py", True, id="exclude-miss"),
        pytest.param({"includes": ["**/*.py"], "excludes": ["test_*"]}, "test_a.py", False, id="exclude-wins"),
    ],
)
def test_shouldkeep_valid_applies_includes_and_excludes(make_rule, kwargs, relative, expected) -> None:
    """It keeps a path matching an include (if any) and no exclude."""
    root = Path("/root")

    assert compare("eq", utils.should_keep(root / relative, root, make_rule(**kwargs)), expected)


# --- render_variables ---
@pytest.mark.parametrize(
    ("content", "variables", "expected"),
    [
        pytest.param("a __X__ b", {"__X__": "1"}, "a 1 b", id="single"),
        pytest.param("__X__ __X__", {"__X__": "1"}, "1 1", id="repeated"),
        pytest.param("__X__ __Y__", {"__X__": "1", "__Y__": "2"}, "1 2", id="several"),
        pytest.param("plain", {"__X__": "1"}, "plain", id="absent-key"),
        pytest.param("__X__", {}, "__X__", id="no-variables"),
    ],
)
def test_rendervariables_valid_replaces_keys(content, variables, expected) -> None:
    """It replaces every occurrence of each key by its value."""
    assert compare("eq", utils.render_variables(content, variables), expected)


# --- is_broken_symlink ---
def test_isbrokensymlink_valid_dangling_link_is_broken(tmp_path: Path) -> None:
    """It reports a symlink to a missing target as broken."""
    link = tmp_path / "link"
    link.symlink_to(tmp_path / "missing")

    assert compare("eq", utils.is_broken_symlink(link), True)


def test_isbrokensymlink_valid_working_link_is_not_broken(tmp_path: Path) -> None:
    """It does not report a symlink to an existing target."""
    target = _write(tmp_path / "t")
    link = tmp_path / "link"
    link.symlink_to(target)

    assert compare("eq", utils.is_broken_symlink(link), False)


def test_isbrokensymlink_valid_regular_file_is_not_broken(tmp_path: Path) -> None:
    """It does not report a regular file."""
    assert compare("eq", utils.is_broken_symlink(_write(tmp_path / "f")), False)


# --- repair_broken_links ---
def test_repairbrokenlinks_valid_removes_broken_link(tmp_path: Path) -> None:
    """It removes a broken symlink."""
    link = tmp_path / "link"
    link.symlink_to(tmp_path / "missing")

    utils.repair_broken_links([link])

    assert compare("eq", link.is_symlink(), False)


def test_repairbrokenlinks_valid_keeps_working_link(tmp_path: Path) -> None:
    """It keeps a symlink whose target exists."""
    link = tmp_path / "link"
    link.symlink_to(_write(tmp_path / "t"))

    utils.repair_broken_links([link])

    assert compare("eq", link.is_symlink(), True)


def test_repairbrokenlinks_valid_interactive_accepted_removes_link(tmp_path: Path, mock_prompter) -> None:
    """It removes a broken link the user agreed to rebuild."""
    link = tmp_path / "link"
    link.symlink_to(tmp_path / "missing")

    utils.repair_broken_links([link], interactive=True)

    assert compare("eq", link.is_symlink(), False)


def test_repairbrokenlinks_valid_interactive_declined_keeps_link(tmp_path: Path, mock_prompter) -> None:
    """It keeps a broken link the user declined to rebuild."""
    mock_prompter.ask_yn.return_value = False
    link = tmp_path / "link"
    link.symlink_to(tmp_path / "missing")

    utils.repair_broken_links([link], interactive=True)

    assert compare("eq", link.is_symlink(), True)


def test_repairbrokenlinks_valid_non_interactive_never_prompts(tmp_path: Path, mock_prompter) -> None:
    """It does not prompt when interactive is False."""
    link = tmp_path / "link"
    link.symlink_to(tmp_path / "missing")

    utils.repair_broken_links([link])

    mock_prompter.ask_yn.assert_not_called()


# --- remove_installer_links ---
def test_removeinstallerlinks_valid_removes_link_into_installer(tmp_path: Path) -> None:
    """It removes a symlink targeting the installer root, even a dangling one."""
    work, installer = tmp_path / "work", tmp_path / "installer"
    work.mkdir()
    link = work / "link"
    link.symlink_to(installer / "prod" / "a")

    utils.remove_installer_links(work, installer)

    assert compare("eq", link.is_symlink(), False)


def test_removeinstallerlinks_valid_removes_relative_link_into_installer(tmp_path: Path) -> None:
    """It resolves relative link targets lexically before comparing."""
    work, installer = tmp_path / "work", tmp_path / "installer"
    work.mkdir()
    link = work / "link"
    link.symlink_to(Path(os.path.relpath(installer / "prod", work)))

    utils.remove_installer_links(work, installer)

    assert compare("eq", link.is_symlink(), False)


def test_removeinstallerlinks_valid_keeps_foreign_link(tmp_path: Path) -> None:
    """It keeps a symlink pointing outside the installer root."""
    work = tmp_path / "work"
    work.mkdir()
    link = work / "link"
    link.symlink_to(_write(tmp_path / "other" / "f"))

    utils.remove_installer_links(work, tmp_path / "installer")

    assert compare("eq", link.is_symlink(), True)


def test_removeinstallerlinks_valid_keeps_regular_file(tmp_path: Path) -> None:
    """It keeps regular files."""
    work = tmp_path / "work"
    file = _write(work / "f")

    utils.remove_installer_links(work, tmp_path / "installer")

    assert compare("eq", file.exists(), True)


# --- link_source ---
def test_linksource_valid_file_creates_symlink_to_source(tmp_path: Path) -> None:
    """It symlinks a source file at the target, creating parents."""
    source = _write(tmp_path / "src" / "f")
    target = tmp_path / "work" / "a" / "f"

    utils.link_source(source, target)

    assert compare("eq", target.readlink(), source)


def test_linksource_valid_directory_creates_real_directory(tmp_path: Path) -> None:
    """It creates a real directory (not a link) for a source directory."""
    source = tmp_path / "src"
    source.mkdir()
    target = tmp_path / "work" / "d"

    utils.link_source(source, target)

    assert compare("eq", target.is_dir() and not target.is_symlink(), True)


# --- copy_source ---
def test_copysource_valid_copies_file_content(tmp_path: Path) -> None:
    """It copies a file byte for byte, creating parents."""
    source = _write(tmp_path / "src", "hello __X__")
    target = tmp_path / "work" / "a" / "f"

    utils.copy_source(source, target)

    assert compare("eq", target.read_text(), "hello __X__")


def test_copysource_valid_renders_variables(tmp_path: Path) -> None:
    """It renders placeholders when variables are given."""
    source = _write(tmp_path / "src", "hello __X__")
    target = tmp_path / "work" / "f"

    utils.copy_source(source, target, variables={"__X__": "bob"})

    assert compare("eq", target.read_text(), "hello bob")


def test_copysource_valid_rendered_copy_keeps_file_mode(tmp_path: Path) -> None:
    """It keeps the source file mode on a rendered copy."""
    source = _write(tmp_path / "src", "__X__")
    source.chmod(0o750)
    target = tmp_path / "work" / "f"

    utils.copy_source(source, target, variables={"__X__": "1"})

    assert compare("eq", target.stat().st_mode & 0o777, 0o750)


def test_copysource_valid_directory_creates_directory(tmp_path: Path) -> None:
    """It creates the target directory for a source directory."""
    source = tmp_path / "src"
    source.mkdir()
    target = tmp_path / "work" / "d"

    utils.copy_source(source, target)

    assert compare("eq", target.is_dir(), True)


def test_copysource_valid_dangling_symlink_is_skipped(tmp_path: Path) -> None:
    """It skips a dangling source symlink."""
    source = tmp_path / "src"
    source.symlink_to(tmp_path / "missing")
    target = tmp_path / "work" / "f"

    utils.copy_source(source, target)

    assert compare("eq", target.exists(), False)


# --- iter_sources ---
@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        pytest.param({}, ["a.py", "b.txt", "sub", "sub/c.py"], id="recursive"),
        pytest.param({"recursive": False}, ["a.py", "b.txt", "sub"], id="flat"),
        pytest.param({"includes": ["**/*.py"]}, ["a.py", "sub/c.py"], id="includes"),
        pytest.param({"excludes": ["**/*.py"]}, ["b.txt", "sub"], id="excludes"),
    ],
)
def test_itersources_valid_yields_kept_paths(tmp_path: Path, make_rule, kwargs, expected) -> None:
    """It yields the paths under the root kept by the rule."""
    _write(tmp_path / "a.py")
    _write(tmp_path / "b.txt")
    _write(tmp_path / "sub" / "c.py")

    assert compare("eq", _names(tmp_path, utils.iter_sources(tmp_path, make_rule(**kwargs))), expected)


# --- _is_stale_copy ---
@pytest.mark.parametrize(
    ("source_text", "target_text", "variables", "expected"),
    [
        pytest.param("same", "same", {}, False, id="plain-equal"),
        pytest.param("new", "old", {}, True, id="plain-different"),
        pytest.param("v __X__", "v 1", {"__X__": "1"}, False, id="rendered-equal"),
        pytest.param("v __X__", "v 2", {"__X__": "1"}, True, id="rendered-different"),
    ],
)
def test_isstalecopy_valid_compares_content(tmp_path: Path, source_text, target_text, variables, expected) -> None:
    """It compares the target with the (rendered) source content."""
    source = _write(tmp_path / "s", source_text)
    target = _write(tmp_path / "t", target_text)

    assert compare("eq", utils._is_stale_copy(source, target, variables), expected)  # noqa: SLF001


def test_isstalecopy_valid_symlink_target_is_stale(tmp_path: Path) -> None:
    """It always considers a symlink target stale."""
    source = _write(tmp_path / "s", "x")
    target = tmp_path / "t"
    target.symlink_to(source)

    assert compare("eq", utils._is_stale_copy(source, target, {}), True)  # noqa: SLF001


def test_isstalecopy_valid_directory_source_is_not_stale(tmp_path: Path) -> None:
    """It never considers a directory source stale."""
    source = tmp_path / "s"
    source.mkdir()

    assert compare("eq", utils._is_stale_copy(source, tmp_path / "t", {}), False)  # noqa: SLF001


def test_isstalecopy_valid_directory_target_is_not_stale(tmp_path: Path) -> None:
    """It never considers a directory target stale."""
    source = _write(tmp_path / "s")
    target = tmp_path / "t"
    target.mkdir()

    assert compare("eq", utils._is_stale_copy(source, target, {}), False)  # noqa: SLF001


def test_isstalecopy_valid_dangling_source_is_not_stale(tmp_path: Path) -> None:
    """It never considers a dangling source symlink stale."""
    source = tmp_path / "s"
    source.symlink_to(tmp_path / "missing")

    assert compare("eq", utils._is_stale_copy(source, _write(tmp_path / "t"), {}), False)  # noqa: SLF001


# --- _refresh_copy ---
def test_refreshcopy_valid_replaces_target_with_fresh_copy(tmp_path: Path) -> None:
    """It replaces an outdated target with a fresh copy."""
    source = _write(tmp_path / "s", "new")
    target = _write(tmp_path / "t", "old")

    utils._refresh_copy(source, target, {}, interactive=False)  # noqa: SLF001

    assert compare("eq", target.read_text(), "new")


def test_refreshcopy_valid_symlink_target_does_not_overwrite_source(tmp_path: Path) -> None:
    """It replaces a symlink target instead of writing through it."""
    source = _write(tmp_path / "s", "new")
    target = tmp_path / "t"
    target.symlink_to(source)

    utils._refresh_copy(source, target, {}, interactive=False)  # noqa: SLF001

    assert compare("eq", target.is_symlink(), False)


def test_refreshcopy_valid_interactive_accepted_replaces_target(tmp_path: Path, mock_prompter) -> None:
    """It refreshes when the user agrees."""
    source = _write(tmp_path / "s", "new")
    target = _write(tmp_path / "t", "old")

    utils._refresh_copy(source, target, {}, interactive=True)  # noqa: SLF001

    assert compare("eq", target.read_text(), "new")


def test_refreshcopy_valid_interactive_declined_keeps_target(tmp_path: Path, mock_prompter) -> None:
    """It keeps the target when the user declines."""
    mock_prompter.ask_yn.return_value = False
    source = _write(tmp_path / "s", "new")
    target = _write(tmp_path / "t", "old")

    utils._refresh_copy(source, target, {}, interactive=True)  # noqa: SLF001

    assert compare("eq", target.read_text(), "old")


# --- apply_rule ---
def _apply(tmp_path: Path, rule, **kwargs) -> Path:
    work = tmp_path / "work"
    utils.apply_rule(tmp_path / "product", work, rule, runtime_variables=kwargs.pop("variables", {}), **kwargs)
    return work


def test_applyrule_valid_missing_source_root_does_nothing(tmp_path: Path, make_rule) -> None:
    """It does nothing when the rule's source does not exist."""
    work = _apply(tmp_path, make_rule("core"))

    assert compare("eq", work.exists(), False)


def test_applyrule_valid_link_rule_symlinks_files(tmp_path: Path, make_rule) -> None:
    """It symlinks matching files for a link rule."""
    source = _write(tmp_path / "product" / "core" / "a.py")

    work = _apply(tmp_path, make_rule("core"))

    assert compare("eq", (work / "core" / "a.py").readlink(), source)


def test_applyrule_valid_target_overrides_destination(tmp_path: Path, make_rule) -> None:
    """It writes under the rule's target when set."""
    _write(tmp_path / "product" / "core" / "a.py")

    work = _apply(tmp_path, make_rule("core", target="other"))

    assert compare("eq", (work / "other" / "a.py").is_symlink(), True)


def test_applyrule_valid_copy_rule_renders_placeholders(tmp_path: Path, make_rule) -> None:
    """It copies files and renders the rule's placeholders."""
    _write(tmp_path / "product" / "bin" / "rc", "home=__H__")

    work = _apply(tmp_path, make_rule("bin", RuleAction.COPY, placeholders=["__H__"]), variables={"__H__": "/w", "__U__": "u"})

    assert compare("eq", (work / "bin" / "rc").read_text(), "home=/w")


def test_applyrule_invalid_unknown_placeholder_raises(tmp_path: Path, make_rule) -> None:
    """It fails when a placeholder has no runtime value."""
    _write(tmp_path / "product" / "bin" / "rc")

    with pytest.raises(KeyError):
        _apply(tmp_path, make_rule("bin", RuleAction.COPY, placeholders=["__H__"]))


def test_applyrule_valid_ignore_rule_creates_nothing(tmp_path: Path, make_rule) -> None:
    """It creates nothing for an ignore rule."""
    _write(tmp_path / "product" / "core" / "a.py")

    work = _apply(tmp_path, make_rule("core", RuleAction.IGNORE))

    assert compare("eq", (work / "core" / "a.py").exists(), False)


def test_applyrule_valid_existing_target_is_left_untouched(tmp_path: Path, make_rule) -> None:
    """It leaves an existing target alone when the rule is not a refreshing copy."""
    _write(tmp_path / "product" / "core" / "a.py", "new")
    _write(tmp_path / "work" / "core" / "a.py", "old")

    work = _apply(tmp_path, make_rule("core", RuleAction.COPY))

    assert compare("eq", (work / "core" / "a.py").read_text(), "old")


def test_applyrule_valid_refresh_copy_replaces_stale_target(tmp_path: Path, make_rule) -> None:
    """It replaces a stale target of a refreshing copy rule."""
    _write(tmp_path / "product" / "core" / "a.py", "new")
    _write(tmp_path / "work" / "core" / "a.py", "old")

    work = _apply(tmp_path, make_rule("core", RuleAction.COPY, refresh=True))

    assert compare("eq", (work / "core" / "a.py").read_text(), "new")


def test_applyrule_valid_refresh_ignored_for_link_rule(tmp_path: Path, make_rule) -> None:
    """It does not refresh targets of link rules."""
    _write(tmp_path / "product" / "core" / "a.py", "new")
    _write(tmp_path / "work" / "core" / "a.py", "old")

    work = _apply(tmp_path, make_rule("core", RuleAction.LINK, refresh=True))

    assert compare("eq", (work / "core" / "a.py").read_text(), "old")


def test_applyrule_valid_interactive_declined_keeps_stale_target(tmp_path: Path, make_rule, mock_prompter) -> None:
    """It keeps a stale target the user declined to refresh."""
    mock_prompter.ask_yn.return_value = False
    _write(tmp_path / "product" / "core" / "a.py", "new")
    _write(tmp_path / "work" / "core" / "a.py", "old")

    work = _apply(tmp_path, make_rule("core", RuleAction.COPY, refresh=True), interactive=True)

    assert compare("eq", (work / "core" / "a.py").read_text(), "old")


def test_applyrule_valid_claimed_target_is_skipped(tmp_path: Path, make_rule) -> None:
    """It skips targets already claimed by an earlier product."""
    _write(tmp_path / "product" / "core" / "a.py")
    claimed = {tmp_path / "work" / "core" / "a.py"}

    work = _apply(tmp_path, make_rule("core"), claimed=claimed)

    assert compare("eq", (work / "core" / "a.py").exists(), False)


def test_applyrule_valid_claims_provided_targets(tmp_path: Path, make_rule) -> None:
    """It adds the targets it provides to the claimed set."""
    _write(tmp_path / "product" / "core" / "a.py")
    claimed: set[Path] = set()

    work = _apply(tmp_path, make_rule("core"), claimed=claimed)

    assert compare("in", work / "core" / "a.py", claimed)


# --- apply_rules ---
def test_applyrules_valid_applies_each_rule_in_order(mocker, make_rule) -> None:
    """It applies every rule in order with the shared options."""
    mock_apply = mocker.patch("workarea.utils.apply_rule", autospec=True)
    first, second = make_rule("a"), make_rule("b")
    claimed: set[Path] = set()

    utils.apply_rules(Path("p"), Path("w"), [first, second], runtime_variables={"k": "v"}, claimed=claimed, interactive=True)

    mock_apply.assert_has_calls(
        [
            call(product_root=Path("p"), work_root=Path("w"), rule=rule, runtime_variables={"k": "v"}, claimed=claimed, interactive=True)
            for rule in (first, second)
        ]
    )


def test_applyrules_valid_shares_one_claimed_set_by_default(mocker, make_rule) -> None:
    """It shares one fresh claimed set across rules when none is given."""
    mock_apply = mocker.patch("workarea.utils.apply_rule", autospec=True)

    utils.apply_rules(Path("p"), Path("w"), [make_rule("a"), make_rule("b")], runtime_variables={})

    first, second = mock_apply.call_args_list
    assert compare("is", first.kwargs["claimed"], second.kwargs["claimed"])


# --- setup_kbot_conf ---
def test_setupkbotconf_valid_creates_default_conf(tmp_path: Path) -> None:
    """It creates conf/kbot.conf with the default header."""
    utils.setup_kbot_conf(tmp_path)

    assert compare("in", "# Kbot configuration file", (tmp_path / "conf" / "kbot.conf").read_text())


def test_setupkbotconf_valid_keeps_existing_conf(tmp_path: Path) -> None:
    """It does not overwrite an existing conf/kbot.conf."""
    conf = _write(tmp_path / "conf" / "kbot.conf", "mine")

    utils.setup_kbot_conf(tmp_path)

    assert compare("eq", conf.read_text(), "mine")


# --- setup_runtime_dirs ---
@pytest.mark.parametrize(
    "relative",
    ["logs/httpd", "var/pkl", "var/pkl/storage", "var/pkl/test_results", "var/cache"],
)
def test_setupruntimedirs_valid_creates_directory(tmp_path: Path, relative) -> None:
    """It creates each runtime directory."""
    utils.setup_runtime_dirs(tmp_path)

    assert compare("eq", (tmp_path / relative).is_dir(), True)


# --- setup_products ---
def test_setupproducts_valid_symlinks_product_roots(tmp_path: Path) -> None:
    """It symlinks each product root under products/ by name."""
    product = tmp_path / "inst" / "kbot"
    product.mkdir(parents=True)

    utils.setup_products(tmp_path / "work", [product])

    assert compare("eq", (tmp_path / "work" / "products" / "kbot").readlink(), product)


def test_setupproducts_valid_keeps_existing_target(tmp_path: Path) -> None:
    """It leaves an existing products/<name> entry untouched."""
    existing = tmp_path / "work" / "products" / "kbot"
    existing.mkdir(parents=True)

    utils.setup_products(tmp_path / "work", [tmp_path / "inst" / "kbot"])

    assert compare("eq", existing.is_symlink(), False)


def test_setupproducts_valid_keeps_existing_broken_link(tmp_path: Path) -> None:
    """It leaves an existing broken symlink untouched."""
    products = tmp_path / "work" / "products"
    products.mkdir(parents=True)
    link = products / "kbot"
    link.symlink_to(tmp_path / "gone")

    utils.setup_products(tmp_path / "work", [tmp_path / "inst" / "kbot"])

    assert compare("eq", link.readlink(), tmp_path / "gone")


# --- _load_registry_entries ---
def test_loadregistryentries_valid_skips_product_without_description(tmp_path: Path, mock_product) -> None:
    """It ignores a product root without description.xml."""
    (tmp_path / "kbot").mkdir()

    assert compare("eq", utils._load_registry_entries([tmp_path / "kbot"]), {})  # noqa: SLF001


def test_loadregistryentries_valid_adds_path_and_description(tmp_path: Path, mock_product) -> None:
    """It records the product root and description paths."""
    _write(tmp_path / "kbot" / "description.xml")

    entries = utils._load_registry_entries([tmp_path / "kbot"])  # noqa: SLF001

    assert compare(
        "eq",
        entries["kbot"],
        {
            "name": "kbot",
            "parents": [],
            "build": "",
            "path": str((tmp_path / "kbot").absolute()),
            "description": str((tmp_path / "kbot" / "description.xml").absolute()),
        },
    )


def test_loadregistryentries_valid_merges_description_json(tmp_path: Path, mock_product) -> None:
    """It merges description.json over description.xml when present."""
    _write(tmp_path / "kbot" / "description.xml")
    _write(tmp_path / "kbot" / "description.json")

    utils._load_registry_entries([tmp_path / "kbot"])  # noqa: SLF001

    mock_product.merge.assert_called_once_with(ANY, ANY)


def test_loadregistryentries_valid_first_product_wins_on_duplicate_name(tmp_path: Path, mock_product) -> None:
    """It keeps the first entry when two products share a name."""
    _write(tmp_path / "a" / "kbot" / "description.xml")
    _write(tmp_path / "b" / "kbot" / "description.xml")

    entries = utils._load_registry_entries([tmp_path / "a" / "kbot", tmp_path / "b" / "kbot"])  # noqa: SLF001

    assert compare("eq", entries["kbot"]["path"], str((tmp_path / "a" / "kbot").absolute()))


# --- _order_registry_entries ---
@pytest.mark.parametrize(
    ("parents", "expected"),
    [
        pytest.param({"kbot": []}, ["kbot"], id="single"),
        pytest.param({"app": ["lib"], "lib": ["kbot"], "kbot": []}, ["app", "lib", "kbot"], id="chain"),
        pytest.param(
            {"app": ["a", "b"], "a": ["kbot"], "b": ["kbot"], "kbot": []},
            ["app", "b", "a", "kbot"],
            id="diamond",
        ),
        pytest.param({"x": [], "y": []}, ["y", "x"], id="several-roots"),
        pytest.param({"app": ["ghost"]}, ["app"], id="missing-parent"),
    ],
)
def test_orderregistryentries_valid_orders_children_first(parents, expected) -> None:
    """It orders products children first, parents last."""
    entries = {name: {"parents": value} for name, value in parents.items()}

    assert compare("eq", utils._order_registry_entries(entries), expected)  # noqa: SLF001


@pytest.mark.parametrize(
    "parents",
    [
        pytest.param({"a": ["b"], "b": ["a"]}, id="two-cycle"),
        pytest.param({"root": ["a"], "a": ["b"], "b": ["a"]}, id="cycle-below-root"),
    ],
)
def test_orderregistryentries_invalid_circular_dependency_raises(parents) -> None:
    """It rejects circular product dependencies."""
    entries = {name: {"parents": value} for name, value in parents.items()}

    with pytest.raises(ValueError):
        utils._order_registry_entries(entries)  # noqa: SLF001


# --- setup_products_registry ---
def test_setupproductsregistry_valid_writes_entries_in_pipeline_order(tmp_path: Path, mocker) -> None:
    """It writes var/products.json with the entries in pipeline order."""
    mocker.patch("workarea.utils._load_registry_entries", autospec=True, return_value={"kbot": {"n": 1}, "app": {"n": 2}})
    mocker.patch("workarea.utils._order_registry_entries", autospec=True, return_value=["app", "kbot"])

    utils.setup_products_registry(tmp_path, [])

    assert compare("eq", (tmp_path / "var" / "products.json").read_text(), '[\n    {\n        "n": 2\n    },\n    {\n        "n": 1\n    }\n]')


def test_setupproductsregistry_valid_build_is_the_description_xml_string(tmp_path: Path) -> None:
    """kbot formats 'build' into SQL for a local site: it must not be the installer's build record."""
    installer = tmp_path / "installer"
    site = _write(installer / "site" / "description.xml", '<product name="site" version="" build="" date="" type="site"/>')
    kbot = _write(
        installer / "kbot" / "description.xml", '<product name="kbot" version="2026.01" build="b42" type="framework"/>'
    )
    _write(
        installer / "kbot" / "description.json",
        json.dumps({"name": "kbot", "version": "2026.01", "build": {"commit": "c0ffee", "branch": "dev"}}),
    )

    utils.setup_products_registry(tmp_path / "work", [site.parent, kbot.parent])

    registry = json.loads((tmp_path / "work" / "var" / "products.json").read_text())
    assert compare("eq", {entry["name"]: entry["build"] for entry in registry}, {"site": "", "kbot": "b42"})


def test_setupproductsregistry_invalid_circular_dependency_raises(tmp_path: Path, mocker) -> None:
    """It propagates the circular dependency error."""
    mocker.patch("workarea.utils._load_registry_entries", autospec=True, return_value={})
    mocker.patch("workarea.utils._order_registry_entries", autospec=True, side_effect=ValueError)

    with pytest.raises(ValueError):
        utils.setup_products_registry(tmp_path, [])


# --- thirdparty static ---
@pytest.mark.parametrize(
    ("function", "package"),
    [
        pytest.param(utils.setup_drf_yasg_static, "drf_yasg", id="yasg"),
        pytest.param(utils.setup_drf_spectacular_static, "drf_spectacular_sidecar", id="spectacular"),
    ],
)
def test_setupdrfstatic_valid_delegates_with_package(mocker, function, package) -> None:
    """It links the static assets of its package."""
    mock_setup = mocker.patch("workarea.utils._setup_thirdparty_static", autospec=True)

    function(Path("w"), Path("i"))

    mock_setup.assert_called_once_with(Path("w"), Path("i"), package)


def test_setupthirdpartystatic_valid_links_static_directory(tmp_path: Path, site_packages) -> None:
    """It symlinks the package's static directory into ui/web/static."""
    static = site_packages / "pkg" / "static"
    static.mkdir(parents=True)

    utils._setup_thirdparty_static(tmp_path / "work", tmp_path / "inst", "pkg")  # noqa: SLF001

    assert compare("eq", (tmp_path / "work" / "ui" / "web" / "static").readlink(), static)


def test_setupthirdpartystatic_valid_missing_static_does_nothing(tmp_path: Path, site_packages) -> None:
    """It does nothing when the package has no static directory."""
    utils._setup_thirdparty_static(tmp_path / "work", tmp_path / "inst", "pkg")  # noqa: SLF001

    assert compare("eq", (tmp_path / "work").exists(), False)


def test_setupthirdpartystatic_valid_existing_target_is_kept(tmp_path: Path, site_packages) -> None:
    """It keeps an existing ui/web/static."""
    (site_packages / "pkg" / "static").mkdir(parents=True)
    existing = tmp_path / "work" / "ui" / "web" / "static"
    existing.mkdir(parents=True)

    utils._setup_thirdparty_static(tmp_path / "work", tmp_path / "inst", "pkg")  # noqa: SLF001

    assert compare("eq", existing.is_symlink(), False)


def test_setupthirdpartystatic_valid_unresolved_site_packages_does_nothing(tmp_path: Path, mocker) -> None:
    """It does nothing when the 3rdparty interpreter cannot be resolved."""
    mocker.patch("workarea.utils.resolve_site_packages_dir", autospec=True, return_value=None)

    utils._setup_thirdparty_static(tmp_path / "work", tmp_path / "inst", "pkg")  # noqa: SLF001

    assert compare("eq", (tmp_path / "work").exists(), False)


# --- cleanup_unused_tests_dir ---
def test_cleanupunusedtestsdir_valid_removes_unused_directory(tmp_path: Path) -> None:
    """It removes the workarea tests directory when no product has one."""
    _write(tmp_path / "work" / "tests" / "f")
    (tmp_path / "prod").mkdir()

    utils.cleanup_unused_tests_dir(tmp_path / "work", [tmp_path / "prod"], interactive=False)

    assert compare("eq", (tmp_path / "work" / "tests").exists(), False)


def test_cleanupunusedtestsdir_valid_keeps_directory_used_by_a_product(tmp_path: Path) -> None:
    """It keeps the tests directory when a product has its own."""
    _write(tmp_path / "work" / "tests" / "f")
    (tmp_path / "prod" / "tests").mkdir(parents=True)

    utils.cleanup_unused_tests_dir(tmp_path / "work", [tmp_path / "prod"], interactive=False)

    assert compare("eq", (tmp_path / "work" / "tests").exists(), True)


def test_cleanupunusedtestsdir_valid_missing_directory_does_nothing(tmp_path: Path, mock_prompter) -> None:
    """It does nothing, and never prompts, without a tests directory."""
    utils.cleanup_unused_tests_dir(tmp_path / "work", [], interactive=True)

    mock_prompter.ask_yn.assert_not_called()


def test_cleanupunusedtestsdir_valid_interactive_accepted_removes_directory(tmp_path: Path, mock_prompter) -> None:
    """It removes the directory when the user agrees."""
    _write(tmp_path / "work" / "tests" / "f")

    utils.cleanup_unused_tests_dir(tmp_path / "work", [], interactive=True)

    assert compare("eq", (tmp_path / "work" / "tests").exists(), False)


def test_cleanupunusedtestsdir_valid_interactive_declined_keeps_directory(tmp_path: Path, mock_prompter) -> None:
    """It keeps the directory when the user declines."""
    mock_prompter.ask_yn.return_value = False
    _write(tmp_path / "work" / "tests" / "f")

    utils.cleanup_unused_tests_dir(tmp_path / "work", [], interactive=True)

    assert compare("eq", (tmp_path / "work" / "tests").exists(), True)


# --- runtime_variables ---
@pytest.mark.parametrize(
    ("key", "expected"),
    [
        pytest.param("__KBOT_USER__", "bob", id="user"),
        pytest.param("__KBOT_HOME__", None, id="home"),
    ],
)
def test_runtimevariables_valid_builds_placeholders(tmp_path: Path, mocker, key, expected) -> None:
    """It maps the placeholders to the resolved work root and the current user."""
    mocker.patch("workarea.utils.getpass", autospec=True).getuser.return_value = "bob"

    assert compare("eq", utils.runtime_variables(tmp_path)[key], expected or str(tmp_path.resolve()))


# --- clear_workarea ---
def test_clearworkarea_valid_removes_every_child(populated_work: Path) -> None:
    """It removes every file, directory and symlink under the root."""
    utils.clear_workarea(populated_work)

    assert compare("eq", list(populated_work.iterdir()), [])


def test_clearworkarea_valid_keeps_the_root(populated_work: Path) -> None:
    """It keeps the work root itself."""
    utils.clear_workarea(populated_work)

    assert compare("eq", populated_work.is_dir(), True)


def test_clearworkarea_valid_does_not_follow_symlinks(populated_work: Path) -> None:
    """It removes a symlink without deleting what it points to."""
    utils.clear_workarea(populated_work)

    assert compare("eq", (populated_work.parent / "outside").is_dir(), True)


def test_clearworkarea_valid_keeps_named_entries(tmp_path: Path) -> None:
    """It keeps the named top-level entries, content included, and nothing else."""
    work_root = tmp_path / "work"
    _write(work_root / "var" / "storage" / "x.pdf", "indexed")
    (work_root / "bin").mkdir()
    _write(work_root / "var.txt", "not var")

    utils.clear_workarea(work_root, keep={"var"})

    assert compare("eq", sorted(p.relative_to(work_root).as_posix() for p in work_root.rglob("*")), ["var", "var/storage", "var/storage/x.pdf"])
