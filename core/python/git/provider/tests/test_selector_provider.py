"""Tests for the selector_provider module."""

from pathlib import Path

import pytest

from git.provider.errors import ProviderError
from git.provider.selector_provider import SelectorProvider
from utils.utils_for_unit_tests import compare


def test_selectorprovider_valid_init_keeps_providers(mock_provider) -> None:
    """The given providers are stored in order."""
    assert compare("eq", SelectorProvider([mock_provider]).providers, [mock_provider])


@pytest.mark.parametrize(("kwargs", "expected"), [({}, False), ({"quiet": True}, True)])
def test_selectorprovider_valid_init_quiet(kwargs: dict, expected: bool) -> None:  # noqa: FBT001
    """quiet defaults to False and can be enabled."""
    assert compare("eq", SelectorProvider([], **kwargs).quiet, expected)


def test_clone_and_checkout_valid_delegates_to_first_provider(
    tmp_path: Path, mock_provider, mock_get_branches_to_try, mock_clone_with_branch_fallback, mock_selector_log
) -> None:
    """The first provider is cloned with the ordered branches and commit."""
    SelectorProvider([mock_provider]).clone_and_checkout("repo", tmp_path, branch="dev", commit_id="abc")
    mock_clone_with_branch_fallback.assert_called_once_with(mock_provider, "repo", tmp_path, ["main"], commit_id="abc")


def test_clone_and_checkout_valid_stops_at_first_success(
    tmp_path: Path, mock_provider, mock_get_branches_to_try, mock_clone_with_branch_fallback, mock_selector_log
) -> None:
    """Later providers are not tried once one succeeds."""
    SelectorProvider([mock_provider, mock_provider]).clone_and_checkout("repo", tmp_path)
    assert compare("eq", mock_clone_with_branch_fallback.call_count, 1)


def test_clone_and_checkout_valid_falls_back_to_next_provider(
    tmp_path: Path, mock_provider, mock_get_branches_to_try, mock_clone_with_branch_fallback, mock_selector_log
) -> None:
    """A failing provider is followed by the next one."""
    mock_clone_with_branch_fallback.side_effect = [ProviderError("down"), "main"]
    SelectorProvider([mock_provider, mock_provider]).clone_and_checkout("repo", tmp_path)
    assert compare("eq", mock_clone_with_branch_fallback.call_count, 2)


def test_clone_and_checkout_valid_creates_target_path(
    tmp_path: Path, mock_provider, mock_get_branches_to_try, mock_clone_with_branch_fallback, mock_selector_log
) -> None:
    """The target directory is created before cloning."""
    target = tmp_path / "a" / "b"
    SelectorProvider([mock_provider]).clone_and_checkout("repo", str(target))
    assert compare("eq", target.is_dir(), True)


def test_clone_and_checkout_valid_orders_branches_without_provider_branches(
    tmp_path: Path, mock_provider, mock_get_branches_to_try, mock_clone_with_branch_fallback, mock_selector_log
) -> None:
    """A provider without ``branches`` contributes no fallback branches."""
    SelectorProvider([mock_provider]).clone_and_checkout("repo", tmp_path, branch="dev")
    mock_get_branches_to_try.assert_called_once_with([], "dev")


def test_clone_and_checkout_valid_orders_branches_with_provider_branches(
    mocker, tmp_path: Path, mock_get_branches_to_try, mock_clone_with_branch_fallback, mock_selector_log
) -> None:
    """A provider's configured ``branches`` are used as fallbacks."""
    provider = mocker.create_autospec(SelectorProvider, instance=True)
    provider.branches = ["main", "dev"]
    SelectorProvider([provider]).clone_and_checkout("repo", tmp_path)
    mock_get_branches_to_try.assert_called_once_with(["main", "dev"], None)


def test_clone_and_checkout_valid_records_branch_used(
    tmp_path: Path, mock_provider, mock_get_branches_to_try, mock_clone_with_branch_fallback, mock_selector_log
) -> None:
    """get_branch returns the branch the provider used."""
    selector = SelectorProvider([mock_provider])
    selector.clone_and_checkout("repo", tmp_path)
    assert compare("eq", selector.get_branch(), "main")


def test_clone_and_checkout_valid_records_provider_name(
    tmp_path: Path, mock_provider, mock_get_branches_to_try, mock_clone_with_branch_fallback, mock_selector_log
) -> None:
    """The name of the successful provider becomes the selector name."""
    mock_provider.get_name.return_value = "bitbucket"
    selector = SelectorProvider([mock_provider])
    selector.clone_and_checkout("repo", tmp_path)
    assert compare("eq", selector.name, "bitbucket")


def test_clone_and_checkout_valid_ignores_get_name_failure(
    tmp_path: Path, mock_provider, mock_get_branches_to_try, mock_clone_with_branch_fallback, mock_selector_log
) -> None:
    """A failing get_name does not break a successful clone."""
    mock_provider.get_name.side_effect = RuntimeError("boom")
    selector = SelectorProvider([mock_provider])
    selector.clone_and_checkout("repo", tmp_path)
    assert compare("eq", selector.name, "")


def test_clone_and_checkout_valid_keeps_name_when_provider_has_no_get_name(
    mocker, tmp_path: Path, mock_get_branches_to_try, mock_clone_with_branch_fallback, mock_selector_log
) -> None:
    """A duck-typed provider without get_name leaves the name unset."""
    provider = mocker.NonCallableMagicMock(spec_set=[])
    selector = SelectorProvider([provider])
    selector.clone_and_checkout("repo", tmp_path)
    assert compare("eq", selector.name, "")


@pytest.mark.parametrize(
    ("quiet", "level"), [(False, "info"), (True, "debug")], ids=["not_quiet_logs_info", "quiet_logs_debug"]
)
def test_clone_and_checkout_valid_logs_success_level(
    tmp_path: Path,
    mock_provider,
    mock_get_branches_to_try,
    mock_clone_with_branch_fallback,
    mock_selector_log,
    quiet: bool,  # noqa: FBT001
    level: str,
) -> None:
    """Success is logged at info, or at debug when quiet."""
    SelectorProvider([mock_provider], quiet=quiet).clone_and_checkout("repo", tmp_path)
    getattr(mock_selector_log, level).assert_called_once()


@pytest.mark.parametrize(
    ("side_effects", "pattern"),
    [
        pytest.param(
            [ProviderError("storage down"), ProviderError("github down")],
            r"All providers failed to clone repository 'repo':\n.*storage down\n.*github down",
            id="provider_errors_listed",
        ),
        pytest.param(
            [RuntimeError("connection reset")],
            r"Unexpected error: RuntimeError: connection reset",
            id="unexpected_error_with_type",
        ),
        pytest.param([], r"All providers failed to clone repository 'repo':\n$", id="no_providers"),
    ],
)
def test_clone_and_checkout_invalid_all_providers_fail(
    tmp_path: Path,
    mock_provider,
    mock_get_branches_to_try,
    mock_clone_with_branch_fallback,
    mock_selector_log,
    side_effects: list,
    pattern: str,
) -> None:
    """Every provider failure is reported in one ProviderError."""
    mock_clone_with_branch_fallback.side_effect = side_effects
    with pytest.raises(ProviderError, match=pattern):
        SelectorProvider([mock_provider] * len(side_effects)).clone_and_checkout("repo", tmp_path)


def test_remote_exists_valid_stops_at_first_confirmation(mock_provider, mocker, mock_selector_log) -> None:
    """The first confirming provider wins and later ones are not asked."""
    first = mocker.create_autospec(SelectorProvider, spec_set=True, instance=True)
    first.remote_exists.return_value = True
    SelectorProvider([first, mock_provider]).remote_exists("repo")
    mock_provider.remote_exists.assert_not_called()


@pytest.mark.parametrize(
    ("answers", "expected"),
    [
        pytest.param([True], True, id="first_true"),
        pytest.param([False, False], False, id="all_false"),
        pytest.param([RuntimeError("boom"), True], True, id="continues_after_exception"),
        pytest.param([], False, id="no_providers"),
    ],
)
def test_remote_exists_valid_aggregates_providers(
    mock_provider, mock_selector_log, answers: list, expected: bool  # noqa: FBT001
) -> None:
    """remote_exists is True when any provider confirms, errors count as False."""
    mock_provider.remote_exists.side_effect = answers
    assert compare("eq", SelectorProvider([mock_provider] * len(answers)).remote_exists("repo"), expected)


@pytest.mark.parametrize("render", [str, repr])
def test_selectorprovider_valid_string_representation(mock_provider, render) -> None:
    """str and repr list the providers."""
    selector = SelectorProvider([mock_provider])
    assert compare("eq", render(selector), f"SelectorProvider(providers={[mock_provider]})")


def test_get_name_valid_returns_name() -> None:
    """get_name returns the name recorded by the last success."""
    selector = SelectorProvider([])
    selector.name = "github"
    assert compare("eq", selector.get_name(), "github")


def test_get_branch_valid_empty_before_clone() -> None:
    """get_branch is empty before any clone."""
    assert compare("eq", SelectorProvider([]).get_branch(), "")
