"""Tests for ProductDownloadable."""

from __future__ import annotations

from contextlib import suppress
from pathlib import Path

import pytest

from downloadable.product_downloadable import (
    LOCAL_BUILD,
    LOCAL_GIT_WORKING_COPY,
    LOCAL_SYMLINK,
    ProductDownloadable,
)
from utils.product.build import Build
from utils.product.product import Product
from utils.utils_for_unit_tests import compare

XML = "description.xml"
JSON = "description.json"


def _product(name: str = "acme", *, commit: str = "", parents: tuple[str, ...] = ()) -> Product:
    return Product(name=name, build=Build(branch="main", commit=commit), parents=list(parents))


def _touch(directory: Path, names: tuple[str, ...]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    [(directory / name).touch() for name in names]


def _clone_writing_description(_name: str, target: Path, **_kwargs: object) -> None:
    _touch(Path(target), (XML,))


@pytest.fixture
def make_downloadable(mock_provider, mock_table, mock_ensure_directory):  # noqa: ARG001
    """Provide a factory building a ProductDownloadable over the mocked provider and table.

    Replaces: nothing (composes mock_provider, mock_table and mock_ensure_directory).
    Kind: data.
    Behaviour: dependencies are included only when asked for.
    Not exercised: real provider, table and directory creation.
    Scope: function.
    """

    def _make(product: Product, *, include_dependencies: bool = False) -> ProductDownloadable:
        return ProductDownloadable(
            product=product, provider=mock_provider, table=mock_table, include_dependencies=include_dependencies
        )

    return _make


# --- download (single product) ---


def test_download_valid_ensures_target_directory(make_downloadable, mock_ensure_directory, tmp_path: Path) -> None:
    """The target directory is ensured before downloading."""
    make_downloadable(_product()).download(tmp_path)

    mock_ensure_directory.assert_called_once_with(path=tmp_path)


def test_download_valid_starts_installation_row(make_downloadable, mock_table, tmp_path: Path) -> None:
    """The table shows the product as in progress."""
    make_downloadable(_product()).download(tmp_path)

    mock_table.begin_installation.assert_called_once_with("acme")


@pytest.mark.parametrize(
    ("commit", "expected"),
    [pytest.param("", None, id="unpinned"), pytest.param("abc123", "abc123", id="pinned")],
)
def test_download_valid_clones_missing_product(
    make_downloadable, mock_provider, tmp_path: Path, commit: str, expected: str | None
) -> None:
    """A missing product is cloned on its branch, honouring a pinned commit."""
    make_downloadable(_product(commit=commit)).download(tmp_path)

    mock_provider.clone_and_checkout.assert_called_once_with(
        "acme", tmp_path / "acme", branch="main", commit_id=expected
    )


def test_download_valid_reports_success_after_clone(make_downloadable, mock_table, tmp_path: Path) -> None:
    """A fresh clone is reported as a success of the provider."""
    make_downloadable(_product()).download(tmp_path)

    mock_table.complete_installation.assert_called_once_with(
        product_name="acme", provider_name="github", status="success"
    )


@pytest.mark.parametrize(
    "files",
    [
        pytest.param((XML,), id="unpinned-without-json"),
        pytest.param((XML, JSON), id="pinned-matching-json"),
    ],
)
def test_download_valid_skips_up_to_date_product(
    make_downloadable, mock_provider, mock_from_json_file, tmp_path: Path, files: tuple[str, ...]
) -> None:
    """A product already at the pinned commit is not downloaded again."""
    mock_from_json_file.return_value = _product(commit="abc123")
    _touch(tmp_path / "acme", files)

    make_downloadable(_product(commit="abc123" if JSON in files else "")).download(tmp_path)

    mock_provider.clone_and_checkout.assert_not_called()


def test_download_valid_reports_cached_product_as_skipped(make_downloadable, mock_table, tmp_path: Path) -> None:
    """An up to date product is reported as skipped by the cached provider."""
    _touch(tmp_path / "acme", (XML, JSON))

    make_downloadable(_product()).download(tmp_path)

    mock_table.complete_installation.assert_called_once_with(
        product_name="acme", provider_name="github (cached)", status="skipped"
    )


def test_download_valid_redownloads_when_pinned_commit_differs(
    make_downloadable, mock_provider, mock_from_json_file, tmp_path: Path
) -> None:
    """An outdated download is cloned again at the new commit."""
    mock_from_json_file.return_value = _product(commit="old-commit")
    _touch(tmp_path / "acme", (XML, JSON))

    make_downloadable(_product(commit="new-commit")).download(tmp_path)

    mock_provider.clone_and_checkout.assert_called_once_with(
        "acme", tmp_path / "acme", branch="main", commit_id="new-commit"
    )


@pytest.mark.parametrize(
    "files",
    [
        pytest.param((XML, JSON, "removed_in_new_version.py"), id="outdated-download"),
        pytest.param(("partial.tmp",), id="interrupted-download"),
    ],
)
def test_download_valid_cleans_stale_folder_before_cloning(
    make_downloadable, mock_from_json_file, tmp_path: Path, files: tuple[str, ...]
) -> None:
    """Files of a previous or partial download do not survive a new download."""
    mock_from_json_file.return_value = _product(commit="old-commit")
    _touch(tmp_path / "acme", files)

    make_downloadable(_product(commit="new-commit")).download(tmp_path)

    assert compare("not", (tmp_path / "acme" / files[-1]).exists())


@pytest.mark.parametrize(
    "files",
    [
        pytest.param((XML,), id="local-build"),
        pytest.param((XML, JSON, ".git"), id="git-working-copy"),
    ],
)
def test_download_valid_never_replaces_local_copy(
    make_downloadable, mock_provider, mock_from_json_file, tmp_path: Path, files: tuple[str, ...]
) -> None:
    """User-managed copies are never cloned over, even when outdated."""
    mock_from_json_file.return_value = _product("kbot", commit="old-commit")
    _touch(tmp_path / "kbot", files)

    make_downloadable(_product("kbot", commit="new-commit")).download(tmp_path)

    mock_provider.clone_and_checkout.assert_not_called()


@pytest.mark.parametrize(
    ("files", "commit", "details"),
    [
        pytest.param((XML,), "new-commit", "Kept local build (expected commit new-commit)", id="outdated-build"),
        pytest.param((XML,), "", "Kept local build", id="unpinned-build"),
        pytest.param(
            (".git",), "new-commit", "Kept local git working copy (expected commit new-commit)", id="git-copy"
        ),
    ],
)
def test_download_valid_reports_local_copy_as_kept(
    make_downloadable, mock_table, tmp_path: Path, files: tuple[str, ...], commit: str, details: str
) -> None:
    """A user-managed copy is reported as kept, with the expected commit when outdated."""
    _touch(tmp_path / "kbot", files)

    make_downloadable(_product("kbot", commit=commit)).download(tmp_path)

    mock_table.complete_installation.assert_called_once_with(
        product_name="kbot", provider_name="local", status="kept", details=details
    )


def test_download_invalid_product_without_build_raises(make_downloadable, tmp_path: Path) -> None:
    """A product without build metadata cannot be cloned."""
    with pytest.raises(ValueError, match="build information"):
        make_downloadable(Product(name="acme")).download(tmp_path)


def test_download_valid_without_build_reports_error(make_downloadable, mock_table, tmp_path: Path) -> None:
    """A product without build metadata is reported as an error."""
    with suppress(ValueError):
        make_downloadable(Product(name="acme")).download(tmp_path)

    mock_table.complete_installation.assert_called_once_with(
        product_name="acme",
        provider_name="github",
        status="error",
        error_message="Product build information is not available",
    )


# --- local_copy_kind ---


@pytest.mark.parametrize(
    ("files", "expected"),
    [
        pytest.param((".git",), LOCAL_GIT_WORKING_COPY, id="git"),
        pytest.param((XML,), LOCAL_BUILD, id="build-without-json"),
        pytest.param((XML, JSON), None, id="storage-download"),
        pytest.param((), None, id="empty-directory"),
    ],
)
def test_localcopykind_valid_classifies_directory(tmp_path: Path, files: tuple[str, ...], expected: str | None) -> None:
    """A directory is classified by the markers it holds."""
    _touch(tmp_path, files)

    assert compare("eq", ProductDownloadable.local_copy_kind(tmp_path), expected)


def test_localcopykind_valid_symlink(tmp_path: Path) -> None:
    """A symbolic link is a user-managed copy."""
    (tmp_path / "target").mkdir()
    (tmp_path / "link").symlink_to(tmp_path / "target")

    assert compare("eq", ProductDownloadable.local_copy_kind(tmp_path / "link"), LOCAL_SYMLINK)


@pytest.mark.parametrize("name", [pytest.param("absent", id="absent"), pytest.param("file", id="regular-file")])
def test_localcopykind_valid_non_directory_is_not_local_copy(tmp_path: Path, name: str) -> None:
    """A missing path or a plain file is not a user-managed copy."""
    (tmp_path / "file").touch()

    assert compare("is", ProductDownloadable.local_copy_kind(tmp_path / name), None)


# --- _is_up_to_date ---


@pytest.mark.parametrize(
    ("files", "pinned", "existing", "expected"),
    [
        pytest.param((), "", _product(), False, id="no-description"),
        pytest.param((XML,), "", _product(), True, id="unpinned"),
        pytest.param((XML,), "abc", _product(), False, id="pinned-without-json"),
        pytest.param((XML, JSON), "abc", _product(commit="abc"), True, id="pinned-matching"),
        pytest.param((XML, JSON), "abc", _product(commit="old"), False, id="pinned-differing"),
        pytest.param((XML, JSON), "abc", Product(name="acme"), False, id="pinned-json-without-build"),
    ],
)
def test_isuptodate_valid_compares_recorded_commit(
    mock_from_json_file, tmp_path: Path, files: tuple[str, ...], pinned: str, existing: Product, expected: bool
) -> None:
    """A download is current when it exists and, if pinned, records the pinned commit."""
    mock_from_json_file.return_value = existing
    _touch(tmp_path, files)

    assert compare("eq", ProductDownloadable._is_up_to_date(tmp_path, pinned), expected)


# --- download with dependencies ---


@pytest.mark.parametrize(
    ("graph", "expected"),
    [
        pytest.param({"child": ("parent",), "parent": ()}, ["child", "parent"], id="chain"),
        pytest.param({"child": ("parent",), "parent": ("child",)}, ["child", "parent"], id="cycle"),
        pytest.param({"child": ("a", "b"), "a": ("b",), "b": ()}, ["child", "a", "b"], id="shared-parent-cloned-once"),
    ],
)
def test_download_valid_clones_dependencies_once_in_breadth_first_order(
    make_downloadable,
    mock_provider,
    mock_from_xml_file,
    tmp_path: Path,
    graph: dict[str, tuple[str, ...]],
    expected: list[str],
) -> None:
    """Parents are cloned breadth first, each exactly once."""
    mock_provider.clone_and_checkout.side_effect = _clone_writing_description
    mock_from_xml_file.side_effect = lambda path: _product(
        Path(path).parent.name, parents=graph[Path(path).parent.name]
    )

    make_downloadable(_product("child"), include_dependencies=True).download(tmp_path)

    assert compare("eq", [c.args[0] for c in mock_provider.clone_and_checkout.call_args_list], expected)


def test_download_valid_clones_parent_on_main_branch(
    make_downloadable, mock_provider, mock_from_xml_file, tmp_path: Path
) -> None:
    """Parents are cloned on the branch of the main product."""
    mock_provider.clone_and_checkout.side_effect = _clone_writing_description
    mock_from_xml_file.side_effect = lambda path: _product(
        Path(path).parent.name, parents=("parent",) if Path(path).parent.name == "child" else ()
    )

    make_downloadable(_product("child"), include_dependencies=True).download(tmp_path)

    mock_provider.clone_and_checkout.assert_any_call("parent", tmp_path / "parent", branch="main", commit_id=None)


def test_download_invalid_dependency_without_description_raises(make_downloadable, tmp_path: Path) -> None:
    """A clone that produces no description.xml raises."""
    with pytest.raises(ValueError, match=r"description\.xml not found"):
        make_downloadable(_product(), include_dependencies=True).download(tmp_path)


# --- _get_product ---


def test_getproduct_valid_xml_only_returns_xml_product(make_downloadable, mock_from_xml_file, tmp_path: Path) -> None:
    """Without description.json, the XML product is returned as is."""
    _touch(tmp_path / "acme", (XML,))

    assert compare("is", make_downloadable(_product())._get_product(tmp_path, "acme"), mock_from_xml_file.return_value)


def test_getproduct_valid_merges_xml_and_json(
    make_downloadable, mock_from_xml_file, mock_from_json_file, mock_merge, tmp_path: Path
) -> None:
    """With both descriptions, the merged product is returned."""
    _touch(tmp_path / "acme", (XML, JSON))

    assert compare("is", make_downloadable(_product())._get_product(tmp_path, "acme"), mock_merge.return_value)


def test_getproduct_valid_merge_receives_both_products(
    make_downloadable, mock_from_xml_file, mock_from_json_file, mock_merge, tmp_path: Path
) -> None:
    """The XML product is merged with the JSON one."""
    _touch(tmp_path / "acme", (XML, JSON))

    make_downloadable(_product())._get_product(tmp_path, "acme")

    mock_merge.assert_called_once_with(mock_from_xml_file.return_value, mock_from_json_file.return_value)


def test_getproduct_invalid_missing_xml_raises(make_downloadable, tmp_path: Path) -> None:
    """A product folder without description.xml raises ValueError."""
    with pytest.raises(ValueError, match=r"description\.xml not found"):
        make_downloadable(_product())._get_product(tmp_path, "acme")


def test_getproduct_valid_missing_xml_reports_error(make_downloadable, mock_table, tmp_path: Path) -> None:
    """A missing description.xml is reported as an error in the table."""
    with suppress(ValueError):
        make_downloadable(_product())._get_product(tmp_path, "acme")

    mock_table.complete_installation.assert_called_once_with(
        product_name="acme",
        provider_name="github",
        status="error",
        error_message=f"description.xml not found in {tmp_path / 'acme'}",
    )
