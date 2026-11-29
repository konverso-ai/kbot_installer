"""Tests for installer_support.installer_utils."""

import tarfile
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import create_autospec

import httpx
import pytest
from pytest_mock import MockerFixture

from installer_support.installer_utils import (
    _case_insensitive_path_exists,
    _cleanup_orphaned_symlinks,
    _rewrite_absolute_symlink,
    calculate_relative_path,
    ensure_directory,
    extract_tar_member,
    needs_update,
    optimized_download_and_extract,
    optimized_download_and_extract_bis,
    optimized_download_and_extract_ter,
    symlink_file,
    symlink_tree_parallel,
    version_to_branch,
)
from utils.utils_for_unit_tests import compare

_URL = "http://example.com/file.tar.gz"


def _symlink_member(name: str, linkname: str) -> tarfile.TarInfo:
    member = tarfile.TarInfo(name=name)
    member.type = tarfile.SYMTYPE
    member.linkname = linkname
    return member


# --- _case_insensitive_path_exists ---
@pytest.mark.parametrize(
    "existing, query, expected",
    [
        pytest.param(["a.txt"], "a.txt", True, id="exact"),
        pytest.param(["a.txt"], "A.TXT", True, id="other-case"),
        pytest.param(["a.txt"], "b.txt", False, id="absent"),
        pytest.param([], "nodir/x.txt", False, id="parent-missing"),
    ],
)
def test_caseinsensitivepathexists_valid_matches_names_ignoring_case(
    tmp_path: Path, existing: list[str], query: str, expected: bool
) -> None:
    [(tmp_path / name).write_text("x", encoding="utf-8") for name in existing]

    assert compare("eq", _case_insensitive_path_exists(tmp_path / query), expected)


# --- _rewrite_absolute_symlink ---
@pytest.mark.parametrize(
    "name, linkname, expected",
    [
        pytest.param("3rdparty/bin/bzegrep", "/opt/kbot/3rdparty/bin/bzgrep", "bzgrep", id="same-parent"),
        pytest.param("bzegrep", "/opt/bzgrep", "bzgrep", id="no-parent"),
        pytest.param("bin/link", "/other/dir/target", "target", id="other-parent"),
    ],
)
def test_rewriteabsolutesymlink_valid_makes_the_target_relative(name: str, linkname: str, expected: str) -> None:
    assert compare("eq", _rewrite_absolute_symlink(_symlink_member(name, linkname)).linkname, expected)


def test_rewriteabsolutesymlink_valid_does_not_mutate_the_original_member() -> None:
    member = _symlink_member("bin/link", "/opt/target")

    _rewrite_absolute_symlink(member)

    assert compare("eq", member.linkname, "/opt/target")


@pytest.mark.parametrize(
    "member",
    [
        pytest.param(_symlink_member("bin/link", "target"), id="relative-symlink"),
        pytest.param(tarfile.TarInfo(name="file.txt"), id="regular-file"),
    ],
)
def test_rewriteabsolutesymlink_valid_returns_other_members_unchanged(member: tarfile.TarInfo) -> None:
    assert compare("is", _rewrite_absolute_symlink(member), member)


# --- extract_tar_member ---
def test_extracttarmember_valid_extracts_with_the_data_filter(tmp_path: Path) -> None:
    tar = create_autospec(tarfile.TarFile, instance=True, spec_set=True)
    member = tarfile.TarInfo(name="a.txt")

    extract_tar_member(tar, member, tmp_path)

    tar.extract.assert_called_once_with(member, path=tmp_path, filter="data")


def test_extracttarmember_valid_skips_a_member_whose_destination_exists(tmp_path: Path) -> None:
    tar = create_autospec(tarfile.TarFile, instance=True, spec_set=True)
    (tmp_path / "a.txt").write_text("x", encoding="utf-8")

    extract_tar_member(tar, tarfile.TarInfo(name="a.txt"), tmp_path)

    tar.extract.assert_not_called()


def test_extracttarmember_valid_extracts_an_absolute_symlink_as_relative(tmp_path: Path) -> None:
    tar = create_autospec(tarfile.TarFile, instance=True, spec_set=True)

    extract_tar_member(tar, _symlink_member("bin/bzegrep", "/opt/kbot/bin/bzgrep"), tmp_path)

    assert compare("eq", tar.extract.call_args.args[0].linkname, "bzgrep")


def test_extracttarmember_valid_ignores_a_file_exists_error_caused_by_a_case_conflict(
    tmp_path: Path, mocker: MockerFixture
) -> None:
    tar = create_autospec(tarfile.TarFile, instance=True, spec_set=True)
    tar.extract.side_effect = FileExistsError
    mocker.patch(
        "installer_support.installer_utils._case_insensitive_path_exists", autospec=True, side_effect=[False, True]
    )

    assert compare("is", extract_tar_member(tar, tarfile.TarInfo(name="A"), tmp_path), None)


def test_extracttarmember_invalid_reraises_a_file_exists_error_without_conflict(tmp_path: Path) -> None:
    tar = create_autospec(tarfile.TarFile, instance=True, spec_set=True)
    tar.extract.side_effect = FileExistsError

    with pytest.raises(FileExistsError):
        extract_tar_member(tar, tarfile.TarInfo(name="A"), tmp_path)


def test_extracttarmember_invalid_reraises_a_filter_error_for_a_non_symlink(tmp_path: Path) -> None:
    tar = create_autospec(tarfile.TarFile, instance=True, spec_set=True)
    member = tarfile.TarInfo(name="a.txt")
    tar.extract.side_effect = tarfile.FilterError(member)

    with pytest.raises(tarfile.FilterError):
        extract_tar_member(tar, member, tmp_path)


def test_extracttarmember_valid_retries_after_a_filter_error_on_an_absolute_symlink(tmp_path: Path) -> None:
    tar = create_autospec(tarfile.TarFile, instance=True, spec_set=True)
    member = _symlink_member("bin/link", "/opt/target")
    tar.extract.side_effect = [tarfile.FilterError(member), None]

    extract_tar_member(tar, member, tmp_path)

    assert compare("eq", tar.extract.call_count, 2)


# --- version_to_branch ---
@pytest.mark.parametrize(
    "version, env, expected",
    [
        pytest.param("dev", "dev", "dev", id="dev"),
        pytest.param("master", "prod", "master", id="master"),
        pytest.param("2025.03", "prod", "release-2025.03", id="release-prod"),
        pytest.param("2025.03", "dev", "release-2025.03-dev", id="release-dev"),
        pytest.param("2025.03.1", "prod", "release-2025.03.1", id="patch-prod"),
        pytest.param("2025.03-dev", "dev", "release-2025.03-dev", id="dev-suffix"),
        pytest.param("2025.03.1-dev", "prod", "release-2025.03.1-dev", id="dev-suffix-prod-env"),
        pytest.param("", "prod", "release-", id="empty-prod"),
        pytest.param("", "dev", "release--dev", id="empty-dev"),
        pytest.param("v1.0.0", "dev", "release-v1.0.0-dev", id="free-form"),
    ],
)
def test_versiontobranch_valid_maps_version_to_branch(version: str, env: str, expected: str) -> None:
    assert compare("eq", version_to_branch(version, env), expected)


def test_versiontobranch_invalid_rejects_none() -> None:
    with pytest.raises(ValueError, match="must not be None"):
        version_to_branch(None)


# --- ensure_directory ---
@pytest.mark.parametrize("parts", [("new",), ("a", "b", "c")], ids=["single", "nested"])
def test_ensuredirectory_valid_creates_the_directory(tmp_path: Path, parts: tuple[str, ...]) -> None:
    ensure_directory(tmp_path.joinpath(*parts))

    assert compare("eq", tmp_path.joinpath(*parts).is_dir(), True)


@pytest.mark.parametrize("as_str", [True, False], ids=["str", "path"])
def test_ensuredirectory_valid_returns_a_path(tmp_path: Path, as_str: bool) -> None:
    target = tmp_path / "d"

    assert compare("eq", ensure_directory(str(target) if as_str else target), target)


def test_ensuredirectory_valid_accepts_an_existing_directory(tmp_path: Path) -> None:
    assert compare("eq", ensure_directory(tmp_path), tmp_path)


def test_ensuredirectory_invalid_raises_when_a_parent_is_a_file(tmp_path: Path) -> None:
    (tmp_path / "file").write_text("x", encoding="utf-8")

    with pytest.raises(OSError):
        ensure_directory(tmp_path / "file" / "sub")


# --- calculate_relative_path ---
@pytest.mark.parametrize(
    "src, dst, expected",
    [
        pytest.param("source.txt", "dest.txt", "source.txt", id="same-directory"),
        pytest.param("dir1/source.txt", "dir2/dest.txt", "../dir1/source.txt", id="sibling-directories"),
        pytest.param("a/b/source.txt", "c/dest.txt", "../a/b/source.txt", id="nested"),
    ],
)
def test_calculaterelativepath_valid_is_relative_to_the_destination_directory(
    tmp_path: Path, src: str, dst: str, expected: str
) -> None:
    assert compare("eq", calculate_relative_path(tmp_path / src, tmp_path / dst), Path(expected))


def test_calculaterelativepath_valid_accepts_string_paths(tmp_path: Path) -> None:
    assert compare("eq", calculate_relative_path(str(tmp_path / "s"), str(tmp_path / "d")), Path("s"))


def test_calculaterelativepath_valid_falls_back_to_the_absolute_source(tmp_path: Path, mocker: MockerFixture) -> None:
    mocker.patch("installer_support.installer_utils.os.path.relpath", autospec=True, side_effect=ValueError)

    assert compare("eq", calculate_relative_path(tmp_path / "s", tmp_path / "d"), (tmp_path / "s").resolve())


# --- optimized_download_and_extract ---
def test_optimizeddownloadandextract_valid_extracts_the_archive(
    tmp_path: Path,
    mock_httpx_stream: Any,
    make_tar_gz: Callable[..., bytes],
    isolated_tempdir: Path,
) -> None:
    mock_httpx_stream.response.iter_bytes.return_value = iter([make_tar_gz({"test.txt": b"content"})])

    optimized_download_and_extract(_URL, tmp_path / "out")

    assert compare("eq", (tmp_path / "out" / "test.txt").read_text(encoding="utf-8"), "content")


def test_optimizeddownloadandextract_valid_removes_its_temporary_file(
    tmp_path: Path, mock_httpx_stream: Any, make_tar_gz: Callable[..., bytes], isolated_tempdir: Path
) -> None:
    mock_httpx_stream.response.iter_bytes.return_value = iter([make_tar_gz({"t": b"c"})])

    optimized_download_and_extract(_URL, tmp_path / "out")

    assert compare("eq", list(isolated_tempdir.iterdir()), [])


def test_optimizeddownloadandextract_valid_streams_the_url_with_auth(
    tmp_path: Path, mock_httpx_stream: Any, make_tar_gz: Callable[..., bytes], isolated_tempdir: Path
) -> None:
    auth = create_autospec(httpx.Auth, instance=True)
    mock_httpx_stream.response.iter_bytes.return_value = iter([make_tar_gz({"t": b"c"})])

    optimized_download_and_extract(_URL, tmp_path / "out", auth)

    mock_httpx_stream.assert_called_once_with("GET", _URL, timeout=60.0, auth=auth)


def test_optimizeddownloadandextract_invalid_propagates_http_errors(
    tmp_path: Path, mock_httpx_stream: Any, isolated_tempdir: Path
) -> None:
    mock_httpx_stream.response.raise_for_status.side_effect = httpx.HTTPError("404")

    with pytest.raises(httpx.HTTPError):
        optimized_download_and_extract(_URL, tmp_path / "out")


# --- optimized_download_and_extract_bis ---
def test_optimizeddownloadandextractbis_valid_extracts_the_archive(
    tmp_path: Path, mock_httpx_stream: Any, make_tar_gz: Callable[..., bytes]
) -> None:
    mock_httpx_stream.response.iter_bytes.return_value = iter([make_tar_gz({"bis.txt": b"bis"})])

    optimized_download_and_extract_bis(_URL, tmp_path / "out")

    assert compare("eq", (tmp_path / "out" / "bis.txt").read_text(encoding="utf-8"), "bis")


def test_optimizeddownloadandextractbis_valid_streams_the_url_with_auth(
    tmp_path: Path, mock_httpx_stream: Any, make_tar_gz: Callable[..., bytes]
) -> None:
    auth = create_autospec(httpx.Auth, instance=True)
    mock_httpx_stream.response.iter_bytes.return_value = iter([make_tar_gz({"t": b"c"})])

    optimized_download_and_extract_bis(_URL, tmp_path / "out", auth)

    mock_httpx_stream.assert_called_once_with("GET", _URL, timeout=60.0, auth=auth)


def test_optimizeddownloadandextractbis_invalid_fails_to_read_an_archive_when_the_download_fails(
    tmp_path: Path, mock_httpx_stream: Any
) -> None:
    mock_httpx_stream.response.raise_for_status.side_effect = httpx.HTTPError("500")

    with pytest.raises(tarfile.ReadError):
        optimized_download_and_extract_bis(_URL, tmp_path / "out")


# --- optimized_download_and_extract_ter ---
@pytest.mark.parametrize("chunk_size", [16, 1024 * 1024], ids=["small-chunks", "single-chunk"])
def test_optimizeddownloadandextractter_valid_extracts_the_archive(
    tmp_path: Path, mock_httpx_stream: Any, make_tar_gz: Callable[..., bytes], chunk_size: int
) -> None:
    data = make_tar_gz({"ter.txt": b"ter content"})
    mock_httpx_stream.response.iter_bytes.return_value = iter(
        [data[i : i + chunk_size] for i in range(0, len(data), chunk_size)]
    )

    optimized_download_and_extract_ter(_URL, tmp_path / "out")

    assert compare("eq", (tmp_path / "out" / "ter.txt").read_text(encoding="utf-8"), "ter content")


def test_optimizeddownloadandextractter_valid_streams_the_url_with_auth(
    tmp_path: Path, mock_httpx_stream: Any, make_tar_gz: Callable[..., bytes]
) -> None:
    auth = create_autospec(httpx.Auth, instance=True)
    mock_httpx_stream.response.iter_bytes.return_value = iter([make_tar_gz({"t": b"c"})])

    optimized_download_and_extract_ter(_URL, tmp_path / "out", auth)

    mock_httpx_stream.assert_called_once_with("GET", _URL, timeout=60.0, auth=auth)


def test_optimizeddownloadandextractter_invalid_propagates_the_download_error(
    tmp_path: Path, mock_httpx_stream: Any
) -> None:
    mock_httpx_stream.response.raise_for_status.side_effect = httpx.HTTPError("500")

    with pytest.raises(httpx.HTTPError):
        optimized_download_and_extract_ter(_URL, tmp_path / "out")


# --- needs_update ---
@pytest.mark.parametrize(
    "kind, expected",
    [
        pytest.param("missing", True, id="missing"),
        pytest.param("file", True, id="regular-file"),
        pytest.param("correct", False, id="up-to-date-symlink"),
        pytest.param("wrong", True, id="other-target"),
        pytest.param("broken", True, id="broken-symlink"),
    ],
)
def test_needsupdate_valid_tells_whether_the_symlink_must_be_rebuilt(
    make_dest_path: Callable[[str], tuple[Path, Path]], kind: str, expected: bool
) -> None:
    source, dest = make_dest_path(kind)

    assert compare("eq", needs_update(dest, source), expected)


def test_needsupdate_valid_requires_update_when_the_link_cannot_be_read(
    make_dest_path: Callable[[str], tuple[Path, Path]], mocker: MockerFixture
) -> None:
    source, dest = make_dest_path("correct")
    mocker.patch.object(Path, "readlink", autospec=True, side_effect=OSError)

    assert compare("eq", needs_update(dest, source), True)


# --- symlink_file ---
@pytest.mark.parametrize("kind", ["missing", "file", "wrong", "broken"])
def test_symlinkfile_valid_links_the_destination_to_the_source(
    make_dest_path: Callable[[str], tuple[Path, Path]], kind: str
) -> None:
    source, dest = make_dest_path(kind)

    symlink_file(source, dest)

    assert compare("eq", dest.readlink(), Path("../src/f.txt"))


def test_symlinkfile_valid_leaves_an_up_to_date_destination_alone(
    make_dest_path: Callable[[str], tuple[Path, Path]], mocker: MockerFixture
) -> None:
    source, dest = make_dest_path("missing")
    mocker.patch("installer_support.installer_utils.needs_update", autospec=True, return_value=False)

    symlink_file(source, dest)

    assert compare("eq", dest.exists(), False)


# --- _cleanup_orphaned_symlinks ---
@pytest.mark.parametrize(
    "target, kept",
    [
        pytest.param("real.txt", True, id="relative-existing"),
        pytest.param("gone.txt", False, id="relative-missing"),
        pytest.param("{tmp}/real.txt", True, id="absolute-existing"),
        pytest.param("{tmp}/gone.txt", False, id="absolute-missing"),
    ],
)
def test_cleanuporphanedsymlinks_valid_removes_only_symlinks_to_missing_targets(
    tmp_path: Path, target: str, kept: bool
) -> None:
    (tmp_path / "real.txt").write_text("x", encoding="utf-8")
    (tmp_path / "link").symlink_to(target.format(tmp=tmp_path))

    _cleanup_orphaned_symlinks(tmp_path)

    assert compare("eq", (tmp_path / "link").is_symlink(), kept)


def test_cleanuporphanedsymlinks_valid_ignores_a_missing_directory(tmp_path: Path) -> None:
    assert compare("is", _cleanup_orphaned_symlinks(tmp_path / "absent"), None)


def test_cleanuporphanedsymlinks_valid_removes_a_symlink_that_cannot_be_read(
    tmp_path: Path, mocker: MockerFixture
) -> None:
    (tmp_path / "real.txt").write_text("x", encoding="utf-8")
    (tmp_path / "link").symlink_to("real.txt")
    mocker.patch.object(Path, "readlink", autospec=True, side_effect=OSError)

    _cleanup_orphaned_symlinks(tmp_path)

    assert compare("eq", (tmp_path / "link").is_symlink(), False)


def test_cleanuporphanedsymlinks_valid_ignores_a_symlink_that_cannot_be_removed(
    tmp_path: Path, mocker: MockerFixture
) -> None:
    (tmp_path / "link").symlink_to("gone.txt")
    mocker.patch.object(Path, "unlink", autospec=True, side_effect=OSError)

    assert compare("is", _cleanup_orphaned_symlinks(tmp_path), None)


# --- symlink_tree_parallel ---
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


@pytest.mark.parametrize(
    "pattern, expected",
    [
        pytest.param(None, ["a.py", "b.txt", "sub/c.py"], id="all-files"),
        pytest.param("*.py", ["a.py", "sub/c.py"], id="single-pattern"),
        pytest.param(["*.py", "*.txt"], ["a.py", "b.txt", "sub/c.py"], id="several-patterns"),
        pytest.param([], [], id="no-pattern"),
    ],
)
def test_symlinktreeparallel_valid_links_the_matching_files(
    tmp_path: Path, make_source_tree: Path, pattern: str | list[str] | None, expected: list[str]
) -> None:
    dest = tmp_path / "dest"

    symlink_tree_parallel(make_source_tree, dest, pattern=pattern)

    links = sorted(p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_symlink())
    assert compare("eq", links, expected)


def test_symlinktreeparallel_valid_links_resolve_to_the_source_files(tmp_path: Path, make_source_tree: Path) -> None:
    dest = tmp_path / "dest"

    symlink_tree_parallel(make_source_tree, dest)

    assert compare("eq", (dest / "sub" / "c.py").resolve(), (make_source_tree / "sub" / "c.py").resolve())


def test_symlinktreeparallel_valid_can_run_twice(tmp_path: Path, make_source_tree: Path) -> None:
    dest = tmp_path / "dest"
    symlink_tree_parallel(make_source_tree, dest)

    symlink_tree_parallel(make_source_tree, dest)

    assert compare("eq", sorted(p.name for p in dest.rglob("*") if p.is_symlink()), ["a.py", "b.txt", "c.py"])


def test_symlinktreeparallel_valid_cleans_orphaned_symlinks_of_the_destination(
    tmp_path: Path, make_source_tree: Path, mocker: MockerFixture
) -> None:
    mock_cleanup = mocker.patch("installer_support.installer_utils._cleanup_orphaned_symlinks", autospec=True)

    symlink_tree_parallel(make_source_tree, tmp_path / "dest")

    mock_cleanup.assert_called_once_with((tmp_path / "dest").resolve())


def test_symlinktreeparallel_invalid_rejects_a_destination_that_contains_the_source(
    tmp_path: Path, make_source_tree: Path
) -> None:
    with pytest.raises(ValueError, match="cannot be a parent"):
        symlink_tree_parallel(make_source_tree, tmp_path)
