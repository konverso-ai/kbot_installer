"""Tests for installer_support.installation_table."""

from typing import Any
from unittest.mock import call

import pytest
from pytest_mock import MockerFixture
from rich.cells import cell_len

from installer_support.installation_table import InstallationResult, InstallationTable
from utils.utils_for_unit_tests import compare

_LONG_NAME = "qa-ev-202503.customer-site.konverso.ai"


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
    table.fit_product_names(["kbot", _LONG_NAME])
    table.complete_installation("kbot", "local", "kept", details="DETAILS")
    table.complete_installation(_LONG_NAME, "bitbucket (cached)", "skipped", details="DETAILS")
    table.complete_installation("ithd", "storage", "success", details="DETAILS")
    table.complete_installation("gsuite", "storage", "error", error_message="DETAILS")
    return [c.args[0] for c in mock_console_cls.return_value.print.call_args_list]


@pytest.mark.parametrize("attribute", ["error_message", "details"])
def test_installationresult_valid_defaults_optional_fields_to_none(attribute: str) -> None:
    assert compare("is", getattr(InstallationResult("p", "g", "success"), attribute), None)


def test_installationresult_valid_keeps_the_given_fields() -> None:
    result = InstallationResult("p", "g", "error", "boom", "more")

    assert compare("eq", (result.product_name, result.provider_name, result.status, result.error_message, result.details), ("p", "g", "error", "boom", "more"))


def test_installationtable_valid_starts_without_results(table: InstallationTable) -> None:
    assert compare("eq", table.results, [])


@pytest.mark.parametrize("attribute, kwargs", [("verbose", {"verbose": True}), ("show_unchanged", {"show_unchanged": True})])
def test_installationtable_valid_stores_the_flags(mock_console_cls: Any, attribute: str, kwargs: dict[str, bool]) -> None:
    assert compare("eq", getattr(InstallationTable(**kwargs), attribute), True)


def test_installationtable_valid_creates_a_console(mock_console_cls: Any) -> None:
    InstallationTable()

    mock_console_cls.assert_called_once_with()


@pytest.mark.parametrize(
    "names, expected",
    [
        pytest.param([], 22, id="no-name"),
        pytest.param(["short"], 22, id="short-name-keeps-default"),
        pytest.param(["x" * 30, "y"], 32, id="longest-name-plus-gap"),
    ],
)
def test_fitproductnames_valid_widens_the_product_column(table: InstallationTable, names: list[str], expected: int) -> None:
    table.fit_product_names(names)

    assert compare("eq", table._product_width, expected)


def test_begininstallation_valid_prints_an_in_progress_line_without_newline(
    table: InstallationTable, mock_console_cls: Any
) -> None:
    table.begin_installation("prod")

    expected = "prod" + " " * 18 + "-" + " " * 19 + "⏳ In progress" + " " * 4
    mock_console_cls.return_value.print.assert_called_once_with(expected, end="\r", highlight=False)


def test_begininstallation_valid_remembers_the_line_width(table: InstallationTable) -> None:
    table.begin_installation("prod")

    assert compare("eq", table._progress_line_width, 60)


@pytest.mark.parametrize("name, width", [("p" * 30, 32), ("p", 22)])
def test_begininstallation_valid_widens_the_product_column_for_a_long_name(
    table: InstallationTable, name: str, width: int
) -> None:
    table.begin_installation(name)

    assert compare("eq", table._product_width, width)


def test_completeinstallation_valid_records_the_result(table: InstallationTable) -> None:
    table.complete_installation("p", "g", "success", details="d")

    assert compare("eq", table.results, [InstallationResult("p", "g", "success", None, "d")])


def test_completeinstallation_valid_hides_skipped_products_without_verbose(
    table: InstallationTable, mock_console_cls: Any
) -> None:
    table.complete_installation("p", "g", "skipped")

    mock_console_cls.return_value.print.assert_not_called()


def test_completeinstallation_valid_clears_the_progress_line_of_a_skipped_product(
    table: InstallationTable, mock_console_cls: Any
) -> None:
    table.begin_installation("p")
    table.complete_installation("p", "g", "skipped")

    mock_console_cls.return_value.print.assert_called_with(" " * 60, end="\r", highlight=False)


def test_completeinstallation_valid_prints_the_result_line(table: InstallationTable, mock_console_cls: Any) -> None:
    table.complete_installation("prod1", "bitbucket", "success")

    expected = "prod1" + " " * 17 + "bitbucket" + " " * 11 + "✅ Success" + " " * 8
    mock_console_cls.return_value.print.assert_called_once_with(expected, highlight=False)


def test_completeinstallation_valid_overwrites_the_whole_progress_line(
    table: InstallationTable, mock_console_cls: Any
) -> None:
    table.begin_installation("prod1")
    table.complete_installation("prod1", "bitbucket", "success")

    assert compare("eq", cell_len(mock_console_cls.return_value.print.call_args.args[0]), 60)


def test_completeinstallation_valid_resets_the_progress_state(table: InstallationTable) -> None:
    table.begin_installation("prod1")
    table.complete_installation("prod1", "bitbucket", "success")

    assert compare("is", table._progress_product, None)


@pytest.mark.parametrize(
    "status, kwargs, fragments",
    [
        pytest.param("kept", {"details": "Kept local build"}, "📌 Kept", id="kept-always-shown"),
        pytest.param("error", {"error_message": "Connection failed"}, "Connection failed", id="error-message"),
        pytest.param("success", {}, "✅ Success", id="success"),
    ],
)
def test_completeinstallation_valid_shows_status_and_details_without_verbose(
    table: InstallationTable, mock_console_cls: Any, status: str, kwargs: dict[str, str], fragments: str
) -> None:
    table.complete_installation("p", "g", status, **kwargs)

    assert compare("in", fragments, mock_console_cls.return_value.print.call_args.args[0])


def test_completeinstallation_valid_reports_unchanged_products_as_up_to_date(mock_console_cls: Any) -> None:
    table = InstallationTable(show_unchanged=True)

    table.complete_installation("p", "g", "skipped", details="dev already at abc123")

    assert compare("in", "✔ Up to date", mock_console_cls.return_value.print.call_args.args[0])


def test_addresult_valid_records_without_printing(table: InstallationTable, mock_console_cls: Any) -> None:
    table.add_result("p", "g", "error", "boom")

    assert compare("eq", table.results, [InstallationResult("p", "g", "error", "boom")])


def test_addresult_valid_records_unchanged_products_as_up_to_date(mock_console_cls: Any) -> None:
    table = InstallationTable(show_unchanged=True)

    table.add_result("p", "g", "skipped")

    assert compare("eq", table.results[0].status, "up_to_date")


def test_addresult_valid_displays_immediately_through_complete_installation(
    mocker: MockerFixture, table: InstallationTable
) -> None:
    mock_complete = mocker.patch.object(InstallationTable, "complete_installation", autospec=True)

    table.add_result("p", "g", "error", "boom", display_immediately=True)

    mock_complete.assert_called_once_with(table, "p", "g", "error", "boom")


def test_display_valid_reports_empty_results(table: InstallationTable, mock_console_cls: Any) -> None:
    table.display()

    mock_console_cls.return_value.print.assert_called_once_with("No installation results to display.")


def test_display_valid_creates_the_titled_table(table: InstallationTable, mock_table_cls: Any) -> None:
    table.add_result("p", "g", "success")

    table.display()

    mock_table_cls.assert_called_once_with(title="Installation Results")


def test_display_valid_adds_the_four_columns(table: InstallationTable, mock_table_cls: Any) -> None:
    table.add_result("p", "g", "success")

    table.display()

    mock_table_cls.return_value.add_column.assert_has_calls(
        [
            call("Product", style="cyan", no_wrap=True),
            call("Provider", style="magenta"),
            call("Status", justify="center"),
            call("Details", style="dim"),
        ]
    )


@pytest.mark.parametrize(
    "result, row",
    [
        pytest.param(InstallationResult("p", "g", "success"), ("p", "g", "✅ Success", ""), id="success"),
        pytest.param(InstallationResult("p", "g", "error", "boom"), ("p", "g", "❌ Error", "boom"), id="error"),
        pytest.param(InstallationResult("p", "g", "kept", None, "local"), ("p", "g", "📌 Kept", "local"), id="kept"),
    ],
)
def test_display_valid_adds_one_row_per_result(
    table: InstallationTable, mock_table_cls: Any, result: InstallationResult, row: tuple[str, ...]
) -> None:
    table.results.append(result)

    table.display()

    style = table._get_status_style(result.status)
    mock_table_cls.return_value.add_row.assert_called_once_with(*row, style=style)


def test_display_valid_shows_skipped_rows_in_verbose_mode(mock_console_cls: Any, mock_table_cls: Any) -> None:
    table = InstallationTable(verbose=True)
    table.add_result("p", "g", "skipped")

    table.display()

    mock_table_cls.return_value.add_row.assert_called_once_with("p", "g", "⏭️ Skipped", "Already installed", style="yellow")


def test_display_valid_hides_skipped_rows_without_verbose(table: InstallationTable, mock_table_cls: Any) -> None:
    table.add_result("p", "g", "skipped")

    table.display()

    mock_table_cls.return_value.add_row.assert_not_called()


def test_display_valid_prints_the_table(table: InstallationTable, mock_console_cls: Any, mock_table_cls: Any) -> None:
    table.add_result("p", "g", "success")

    table.display()

    mock_console_cls.return_value.print.assert_called_once_with(mock_table_cls.return_value)


@pytest.mark.parametrize(
    "result, expected",
    [
        pytest.param(InstallationResult("p", "g", "success", None, "custom"), "custom", id="details-first"),
        pytest.param(InstallationResult("p", "g", "error", "boom"), "boom", id="error-message"),
        pytest.param(InstallationResult("p", "g", "error"), "", id="error-without-message"),
        pytest.param(InstallationResult("p", "g", "skipped"), "Already installed", id="skipped"),
        pytest.param(InstallationResult("p", "g", "up_to_date"), "Already installed", id="up-to-date"),
        pytest.param(InstallationResult("p", "g", "success"), "", id="success"),
    ],
)
def test_getdetails_valid_picks_the_details_column(table: InstallationTable, result: InstallationResult, expected: str) -> None:
    assert compare("eq", table._get_details(result), expected)


@pytest.mark.parametrize(
    "status, expected",
    [
        ("success", "green"),
        ("error", "red"),
        ("skipped", "yellow"),
        ("up_to_date", "green"),
        ("kept", "cyan"),
        ("in_progress", "blue"),
        ("unknown", "white"),
    ],
)
def test_getstatusstyle_valid_maps_status_to_style(table: InstallationTable, status: str, expected: str) -> None:
    assert compare("eq", table._get_status_style(status), expected)


@pytest.mark.parametrize(
    "status, expected",
    [
        ("success", "✅"),
        ("error", "❌"),
        ("skipped", "⏭️"),
        ("up_to_date", "✔"),
        ("kept", "📌"),
        ("in_progress", "⏳"),
        ("unknown", "❓"),
    ],
)
def test_getstatusicon_valid_maps_status_to_icon(table: InstallationTable, status: str, expected: str) -> None:
    assert compare("eq", table._get_status_icon(status), expected)


def test_getstatustext_valid_joins_icon_and_capitalized_label(table: InstallationTable) -> None:
    assert compare("eq", table._get_status_text("up_to_date"), "✔ Up to date")


@pytest.mark.parametrize(
    "statuses, verbose, expected",
    [
        pytest.param([], False, "No installations performed.", id="empty"),
        pytest.param(["success", "success"], False, "Installation complete: 2 successful", id="success"),
        pytest.param(["error", "error"], False, "Installation complete: 2 failed", id="error"),
        pytest.param(["skipped", "skipped"], False, "Installation complete: nothing to install", id="skipped-hidden"),
        pytest.param(["skipped", "skipped"], True, "Installation complete: 2 skipped", id="skipped-verbose"),
        pytest.param(["kept", "success"], False, "Installation complete: 1 successful, 1 kept (local)", id="kept"),
        pytest.param(["up_to_date"], False, "Installation complete: 1 up to date", id="up-to-date"),
        pytest.param(
            ["skipped", "error", "success", "kept", "up_to_date"],
            True,
            "Installation complete: 1 successful, 1 failed, 1 up to date, 1 kept (local), 1 skipped",
            id="every-status-in-order",
        ),
    ],
)
def test_getsummary_valid_counts_results_by_status(
    mock_console_cls: Any, statuses: list[str], verbose: bool, expected: str
) -> None:
    table = InstallationTable(verbose=verbose)
    table.results = [InstallationResult("p", "g", status) for status in statuses]

    assert compare("eq", table.get_summary(), expected)


def test_formatline_valid_aligns_status_columns_whatever_the_icon_width(printed_lines: list[str]) -> None:
    status_columns = {
        cell_len(line[: line.index(icon)]) for line, icon in zip(printed_lines, ["📌", "⏭️", "✅", "❌"], strict=True)
    }

    assert compare("eq", len(status_columns), 1)


def test_formatline_valid_aligns_details_columns(printed_lines: list[str]) -> None:
    details_columns = {cell_len(line[: line.index("DETAILS")]) for line in printed_lines}

    assert compare("eq", len(details_columns), 1)


def test_formatline_valid_widens_the_columns_for_long_names(printed_lines: list[str]) -> None:
    assert compare("eq", printed_lines[1].startswith(f"{_LONG_NAME}  bitbucket (cached)  "), True)
