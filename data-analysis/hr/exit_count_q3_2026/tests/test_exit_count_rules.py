"""The ways of counting, on a few made-up records."""

import pandas as pd
import pytest
from exit_count_analysis import read_source
from exit_count_rules import (
    came_back,
    checks,
    dashboard_months,
    exits_by_type,
    exits_if_paid_later,
    not_marked_as_left,
    repeated_leavers,
)

START, END = pd.Timestamp("2026-07-01"), pd.Timestamp("2026-09-30")


def terminations(*rows: tuple[str, str, str]) -> pd.DataFrame:
    """Exits as (record, last day, type)."""
    return pd.DataFrame(rows, columns=["employee_id", "termination_date", "termination_type"])


def employees(*rows: tuple[str, str, str | None, str, str]) -> pd.DataFrame:
    """Records as (record, first name, home address, first day, status)."""
    frame = pd.DataFrame(
        rows,
        columns=["employee_id", "first_name", "personal_email", "hire_date", "employment_status"],
    )
    return frame.assign(last_name="Sample")


def test_both_ends_of_the_quarter_count() -> None:
    """The day before and the day after do not."""
    exits = terminations(
        ("1", "2026-06-30", "voluntary"),
        ("2", "2026-07-01", "voluntary"),
        ("3", "2026-09-30", "involuntary"),
        ("4", "2026-10-01", "voluntary"),
    )

    assert exits_by_type(exits, START, END) == {"all": 2, "voluntary": 1, "involuntary": 1}


def test_no_exits_count_as_zero() -> None:
    """An empty table is not an error."""
    assert exits_by_type(terminations(), START, END)["all"] == 0
    assert exits_if_paid_later(terminations(), START, END, 10) == 0


def test_a_month_differs_from_the_12_months_ending_with_it() -> None:
    """July's 12 months start in August 2025 and August's in September 2025."""
    rows = [("2025-07-01", True), ("2025-08-01", True), ("2026-07-01", False), ("2026-09-01", True)]
    months = pd.DataFrame(
        {
            "month_start": [month for month, _ in rows],
            "is_exit": True,
            "is_voluntary_exit": [voluntary for _, voluntary in rows],
        }
    )

    result = dashboard_months(months, START, END)

    assert result["exits"].tolist() == [1, 0, 1]
    assert result["voluntary_exits"].tolist() == [0, 0, 1]
    assert result["exits_12_months"].tolist() == [2, 1, 2]


def test_a_delay_moves_exits_into_and_out_of_the_quarter() -> None:
    """One arrives from June and one leaves for October."""
    exits = terminations(("1", "2026-06-25", "voluntary"), ("2", "2026-09-28", "voluntary"))

    assert exits_if_paid_later(exits, START, END, 0) == 1
    assert exits_if_paid_later(exits, START, END, 3) == 0
    assert exits_if_paid_later(exits, START, END, 10) == 1


def test_only_a_later_record_of_the_same_person_counts_as_coming_back() -> None:
    """Missing addresses never match each other, and an earlier record is not a return."""
    exits = terminations(
        *((record, "2026-08-10", "voluntary") for record in ("name", "mail", "early", "none"))
    )
    records = employees(
        ("name", "Ada", None, "2024-01-01", "terminated"),
        ("name2", "ada", None, "2026-08-11", "active"),
        ("mail", "Bo", "bo@example.com", "2024-01-01", "terminated"),
        ("mail2", "Bob", "bo@example.com", "2026-10-01", "active"),
        ("early", "Cy", None, "2024-01-01", "terminated"),
        ("early0", "Cy", None, "2022-01-01", "terminated"),
        ("none", "Di", None, "2024-01-01", "terminated"),
        ("other", "Ed", None, "2026-10-01", "active"),
    )

    assert came_back(exits, records, START, END) == 2


def test_repeats_and_wrong_status_are_found() -> None:
    """One person left twice; one record is active and one is missing."""
    exits = terminations(
        ("1", "2026-07-05", "voluntary"),
        ("2", "2026-09-05", "voluntary"),
        ("gone", "2026-09-06", "voluntary"),
    )
    records = employees(
        ("1", "Ada", None, "2024-01-01", "terminated"),
        ("2", "Ada", None, "2026-08-01", "active"),
    )

    assert repeated_leavers(exits, records, START, END) == 1
    assert not_marked_as_left(exits, records, START, END) == 2


def test_the_checks_hold_totals_only() -> None:
    """No name, address or record identifier is in the output."""
    exits = terminations(("E77", "2026-07-05", "voluntary"))
    records = employees(("E77", "Ada", "ada@example.com", "2024-01-01", "terminated"))
    months = pd.DataFrame(
        {"month_start": ["2026-07-01"], "is_exit": [True], "is_voluntary_exit": [True]}
    )

    result = checks(exits, records, exits, months)

    assert list(result.columns) == ["check", "count"]
    assert not any(word in result.to_csv() for word in ("E77", "Ada", "ada@"))


def test_a_missing_source_file_is_named(tmp_path) -> None:
    """The reader learns which file to generate."""
    with pytest.raises(FileNotFoundError, match="termination"):
        read_source("termination", tmp_path)
