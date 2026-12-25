"""Count a quarter's exits in every way the two numbers could have been counted, as pure functions.

Every result is a total. Names and home addresses are used only to match records, never returned.
"""

import pandas as pd

QUARTER_START = pd.Timestamp("2026-07-01")
QUARTER_END = pd.Timestamp("2026-09-30")
# The longest delay between the last day employed and the last paid day that is tried.
MAX_DELAY_DAYS = 92


def within(dates: pd.Series, start: pd.Timestamp, end: pd.Timestamp) -> pd.Series:
    """Mark the dates from ``start`` to ``end``, both included."""
    return pd.to_datetime(dates).between(start, end)


def exits_by_type(
    terminations: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp
) -> dict[str, int]:
    """Count ended employments by last day employed: all, voluntary and involuntary."""
    kinds = terminations.loc[within(terminations["termination_date"], start, end)]
    voluntary = int((kinds["termination_type"] == "voluntary").sum())
    return {"all": len(kinds), "voluntary": voluntary, "involuntary": len(kinds) - voluntary}


def dashboard_months(
    employee_months: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp
) -> pd.DataFrame:
    """Return what the dashboard's source gives for each month of the period.

    Returns:
        One row per month: its own exits, its own voluntary exits, and the exits of the 12 months
        ending with it, which is what the dashboard's trend table lists beside that month.
    """
    months = pd.to_datetime(employee_months["month_start"])
    left = employee_months["is_exit"].astype(bool)
    chosen = employee_months["is_voluntary_exit"].astype(bool)
    rows = []
    for month in pd.date_range(start, end, freq="MS"):
        window = months.between(month - pd.DateOffset(months=11), month)
        rows.append(
            {
                "month": month,
                "exits": int((left & (months == month)).sum()),
                "voluntary_exits": int((chosen & (months == month)).sum()),
                "exits_12_months": int((left & window).sum()),
            }
        )
    return pd.DataFrame(rows, columns=["month", "exits", "voluntary_exits", "exits_12_months"])


def exits_if_paid_later(
    terminations: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp, days: int
) -> int:
    """Count exits in the period if everyone's last paid day came ``days`` after their last day."""
    paid = pd.to_datetime(terminations["termination_date"]) + pd.Timedelta(days=days)
    return int(within(paid, start, end).sum())


def came_back(
    terminations: pd.DataFrame, employees: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp
) -> int:
    """Count the period's leavers who have a later employment record.

    A move within the company that was recorded as an exit and a new start would show up here.
    Records belong to one person if the full name or the home address is the same.
    """
    leavers = terminations.loc[
        within(terminations["termination_date"], start, end), ["employee_id", "termination_date"]
    ].merge(_identities(employees), on="employee_id")
    found: set[str] = set()
    for key in ("name", "personal_email"):
        pairs = leavers.dropna(subset=[key]).merge(
            _identities(employees), on=key, suffixes=("", "_other")
        )
        later = pd.to_datetime(pairs["hire_date_other"]) > pd.to_datetime(pairs["termination_date"])
        found |= set(pairs.loc[later, "employee_id"])
    return len(found)


def repeated_leavers(
    terminations: pd.DataFrame, employees: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp
) -> int:
    """Count exits in the period beyond the first of the same full name."""
    leavers = terminations.loc[within(terminations["termination_date"], start, end)]
    names = leavers.merge(_identities(employees), on="employee_id")["name"]
    return int(names.duplicated().sum())


def not_marked_as_left(
    terminations: pd.DataFrame, employees: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp
) -> int:
    """Count the period's exits whose employment record is missing or not marked terminated."""
    leavers = terminations.loc[within(terminations["termination_date"], start, end)]
    status = leavers.merge(employees, on="employee_id", how="left")["employment_status"]
    return int((status != "terminated").sum())


def _identities(employees: pd.DataFrame) -> pd.DataFrame:
    result = employees[["employee_id", "hire_date", "personal_email"]].copy()
    name = employees["first_name"].str.strip() + " " + employees["last_name"].str.strip()
    result["name"] = name.str.lower()
    return result


def checks(
    source_terminations: pd.DataFrame,
    source_employees: pd.DataFrame,
    terminations: pd.DataFrame,
    employee_months: pd.DataFrame,
    start: pd.Timestamp = QUARTER_START,
    end: pd.Timestamp = QUARTER_END,
) -> pd.DataFrame:
    """Return every count the finding rests on, one per row.

    Args:
        source_terminations: Exits as HR recorded them.
        source_employees: Employment records as HR recorded them.
        terminations: The published table of ended employments.
        employee_months: The published table that the dashboard's exits are counted from.
        start: First day of the period.
        end: Last day of the period.
    """
    recorded = exits_by_type(source_terminations, start, end)
    months = dashboard_months(employee_months, start, end)
    delayed = [
        exits_if_paid_later(source_terminations, start, end, days)
        for days in range(MAX_DELAY_DAYS + 1)
    ]
    people = (source_terminations, source_employees, start, end)
    rows = {
        "HR records: exits": recorded["all"],
        "HR records: voluntary": recorded["voluntary"],
        "HR records: involuntary": recorded["involuntary"],
        "Published exits table": exits_by_type(terminations, start, end)["all"],
        "Dashboard source: exits, months added up": int(months["exits"].sum()),
        "Dashboard source: voluntary exits, months added up": int(months["voluntary_exits"].sum()),
        "Dashboard source: 12-month exits, months added up": int(months["exits_12_months"].sum()),
        "Exits of a person already counted": repeated_leavers(*people),
        "Leavers with a later employment record": came_back(*people),
        "Exits not marked as left": not_marked_as_left(*people),
        "Same delay in pay for all: fewest exits": min(delayed),
        "Same delay in pay for all: most exits": max(delayed),
    }
    return pd.DataFrame({"check": rows.keys(), "count": rows.values()})
