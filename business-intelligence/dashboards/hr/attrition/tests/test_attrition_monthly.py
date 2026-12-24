"""Monthly rates by department, over made-up months."""

import pandas as pd
import pytest
from attrition_monthly import MONTHS_SHOWN, by_department

MONTHS = list(pd.date_range("2024-01-01", periods=26, freq="MS"))


def frame(*rows: tuple[int, str, str, float, float]) -> pd.DataFrame:
    """Build rows of month number, department, level, headcount and voluntary exits."""
    return pd.DataFrame(
        [
            (MONTHS[month], department, level, headcount, exits)
            for month, department, level, headcount, exits in rows
        ],
        columns=["month", "department", "level", "headcount", "voluntary"],
    )


def test_a_rate_is_the_months_own_over_the_whole_department() -> None:
    """Levels are added up before dividing."""
    figures = by_department(frame((25, "A", "1", 60, 1), (25, "A", "2", 40, 2)), MONTHS)

    latest = figures.iloc[-1]
    assert (latest["voluntary"], latest["headcount"]) == (3, 100)
    assert latest["rate"] == pytest.approx(0.03)


def test_only_the_latest_months_are_shown() -> None:
    """The window ends with the last month of the data."""
    figures = by_department(frame(*((month, "A", "1", 10, 0) for month in range(26))), MONTHS)

    assert len(figures) == MONTHS_SHOWN
    assert figures["month"].tolist() == MONTHS[2:]


def test_only_a_rate_over_the_threshold_is_marked() -> None:
    """Exactly 2% is not over 2%."""
    figures = by_department(
        frame((25, "A", "1", 100, 2), (25, "B", "1", 99, 2), (25, "C", "1", 100, 0)), MONTHS
    )

    latest = figures[figures["month"] == MONTHS[25]].set_index("department")
    assert latest["over"].to_dict() == {"A": False, "B": True, "C": False}


def test_a_month_with_no_one_has_no_rate_and_is_not_marked() -> None:
    """Neither a missing month nor a department whose last person left has a rate."""
    figures = by_department(frame((24, "A", "1", 5, 0), (25, "A", "1", 0, 1)), MONTHS)

    assert figures["rate"].isna().sum() == MONTHS_SHOWN - 1
    assert not figures["over"].any()


def test_no_rows_give_no_figures() -> None:
    """An empty answer from Cube."""
    assert by_department(frame(), []).empty
