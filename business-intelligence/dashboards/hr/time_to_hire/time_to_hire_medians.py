"""The questions the time to hire dashboard asks Cube, and what it does with the answers.

A median over several months must come from all their offers, never from the monthly medians. So
Cube works out every period the page offers, and nothing here combines two medians.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date

import pandas as pd

VIEW = "hiring"
MONTH = f"{VIEW}.offer_accepted_month"
MEDIAN = f"{VIEW}.median_days_open_to_accept"
OFFERS = f"{VIEW}.offers_accepted"
DIMENSIONS = {"department": "department_name", "family": "job_family", "location": "location_name"}
GRANULARITIES = {"year": "Year", "quarter": "Quarter", "month": "Month"}
RECENT_MONTHS = (12, 6, 3)
ALL = "all"
# A department needs attention when its median is above this. Exactly this many days is fine.
THRESHOLD_DAYS = 45

# Facts about the 2026-11-30 snapshot that the hiring view cannot give. The README says how the
# hires were counted; ``test_time_to_hire_build.py`` counts them again on the full data.
DATA_UNTIL = date(2026, 11, 30)
SNAPSHOT_OFFERS = 1249
RETIRED_TEAM_HIRES = {
    "Customer Operations": 16,
    "Engineering": 8,
    "Field Services": 7,
    "Product": 8,
}

COLUMNS = ["period", "by", "group", "median", "offers"]


@dataclass(frozen=True)
class Period:
    """Months the leads can choose together.

    Attributes:
        key: Names the period in the loaded figures.
        kind: How the page groups the choices, such as ``Quarter``.
        label: What the page calls it.
        start: First month, as its first day.
        end: Last month, as its first day.
    """

    key: str
    kind: str
    label: str
    start: pd.Timestamp
    end: pd.Timestamp


def _key(granularity: str, start: pd.Timestamp) -> str:
    return f"{granularity} {start:%Y-%m}"


def _recent_start(latest: pd.Timestamp, months: int) -> pd.Timestamp:
    return latest - pd.DateOffset(months=months - 1)


def _query(by: str, time: Mapping | None = None) -> dict:
    """Ask for each group's median and offers, leaving out applications with no accepted offer."""
    query = {
        "measures": [MEDIAN, OFFERS],
        "dimensions": [f"{VIEW}.{DIMENSIONS[by]}"],
        "filters": [{"member": MONTH, "operator": "set"}],
    }
    if time:
        query["timeDimensions"] = [{"dimension": MONTH, **time}]
    return query


def to_frame(
    rows: Sequence[Mapping], by: str, *, period: str = ALL, granularity: str | None = None
) -> pd.DataFrame:
    """Turn one answer from Cube into one row per period and group.

    Args:
        rows: Cube's answer.
        by: The dimension asked for, a key of ``DIMENSIONS``.
        period: Key of the period the whole answer covers, when it has no ``granularity``.
        granularity: The time step the answer is split by, if any.
    """
    return pd.DataFrame(
        [
            [
                _key(granularity, pd.Timestamp(row[f"{MONTH}.{granularity}"]))
                if granularity
                else period,
                by,
                str(row[f"{VIEW}.{DIMENSIONS[by]}"] or "Not recorded"),
                float(row[MEDIAN]),
                int(row[OFFERS]),
            ]
            for row in rows
        ],
        columns=COLUMNS,
    )


def month_range(figures: pd.DataFrame) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    """Return the first and last month with an accepted offer, or nothing if there is none."""
    keys = figures.loc[figures["period"].str.startswith("month "), "period"]
    if keys.empty:
        return None
    months = pd.to_datetime(keys.str.removeprefix("month "), format="%Y-%m")
    return months.min(), months.max()


def load_figures(ask: Callable[[dict], Sequence[Mapping]]) -> pd.DataFrame:
    """Load every period the page offers, so that choosing one never asks Cube again.

    Args:
        ask: Runs one query and returns its rows.

    Returns:
        One row per period, dimension and group with at least one accepted offer.
    """
    parts = []
    for by in DIMENSIONS:
        parts.append(to_frame(ask(_query(by)), by))
        for granularity in GRANULARITIES:
            rows = ask(_query(by, {"granularity": granularity}))
            parts.append(to_frame(rows, by, granularity=granularity))
    figures = pd.concat(parts, ignore_index=True)
    span = month_range(figures)
    if span is None:
        return figures
    latest = span[1]
    last_day = latest + pd.offsets.MonthEnd(0)
    recent = []
    for months in RECENT_MONTHS:
        dates = [f"{_recent_start(latest, months):%Y-%m-%d}", f"{last_day:%Y-%m-%d}"]
        for by in DIMENSIONS:
            rows = ask(_query(by, {"dateRange": dates}))
            recent.append(to_frame(rows, by, period=f"last {months}"))
    return pd.concat([figures, *recent], ignore_index=True)


def periods(first: pd.Timestamp, latest: pd.Timestamp) -> dict[str, list[Period]]:
    """List the periods to choose from by kind, with all months first and then the newest first.

    A year or quarter only partly covered by the data is cut to the months that are.
    """
    choices = {
        "All months": [Period(ALL, "All months", "All months", first, latest)],
        "Latest months": [
            Period(
                f"last {months}",
                "Latest months",
                f"Last {months} months",
                max(first, _recent_start(latest, months)),
                latest,
            )
            for months in sorted(RECENT_MONTHS)
        ],
    }
    for granularity, kind in GRANULARITIES.items():
        code = {"year": "Y", "quarter": "Q", "month": "M"}[granularity]
        choices[kind] = [
            Period(
                _key(granularity, span.start_time),
                kind,
                {
                    "year": f"{span.year}",
                    "quarter": f"Q{span.quarter} {span.year}",
                    "month": f"{span.start_time:%B %Y}",
                }[granularity],
                max(first, span.start_time),
                min(latest, span.end_time.normalize().replace(day=1)),
            )
            for span in pd.period_range(first, latest, freq=code)[::-1]
        ]
    return choices


def by_group(figures: pd.DataFrame, period: Period, by: str) -> pd.DataFrame:
    """Return each group's median and offers over a period, slowest first.

    Returns:
        Columns ``group``, ``median``, ``offers`` and ``over``, which is true above
        ``THRESHOLD_DAYS``. A group with no accepted offer in the period has no row.
    """
    chosen = figures[(figures["period"] == period.key) & (figures["by"] == by)]
    chosen = chosen.sort_values(["median", "group"], ascending=[False, True])
    result = chosen[["group", "median", "offers"]].reset_index(drop=True)
    result["over"] = result["median"] > THRESHOLD_DAYS
    return result


def by_month(figures: pd.DataFrame, period: Period) -> pd.DataFrame:
    """Return each department's median for each month of a period, newest month first.

    Every department of the data has a row for every month. Without an accepted offer its median
    is empty, which is not a median of zero.
    """
    rows = figures[figures["by"] == "department"]
    departments = sorted(rows["group"].unique())
    months = pd.date_range(period.start, period.end, freq="MS")[::-1]
    keys = {_key("month", month): month for month in months}
    rows = rows[rows["period"].isin(list(keys))]
    grid = pd.MultiIndex.from_product([months, departments], names=["month", "department"])
    return (
        rows.assign(month=rows["period"].map(keys), department=rows["group"])
        .set_index(["month", "department"])[["median", "offers"]]
        .reindex(grid)
        .fillna({"offers": 0})
        .astype({"offers": int})
        .reset_index()
    )


def is_known_snapshot(figures: pd.DataFrame) -> bool:
    """Say whether this is the data that the facts about the snapshot were counted on.

    The number of accepted offers stands in for it: a refresh would change that number.
    """
    whole = figures[(figures["period"] == ALL) & (figures["by"] == "department")]
    return int(whole["offers"].sum()) == SNAPSHOT_OFFERS


def coverage_note(known: bool, latest: pd.Timestamp) -> str:
    """Say how far the data runs."""
    if known:
        return f"Data runs to {DATA_UNTIL.day} {DATA_UNTIL:%B %Y}. It is not refreshed weekly."
    return f"The latest accepted offer in this data is from {latest:%B %Y}."


def retired_teams_note(known: bool) -> str:
    """Say how many hires may count in the wrong department, or that nobody has counted them."""
    if known:
        affected = sum(RETIRED_TEAM_HIRES.values())
        number = f"{affected} of {SNAPSHOT_OFFERS:,} hires, over all months,"
        split = ", ".join(f"{name} {hires}" for name, hires in RETIRED_TEAM_HIRES.items())
        detail = f" Where they count now: {split}."
    else:
        number, detail = "Some hires", " How many has not been counted for this data."
    return (
        f"**{number} may be counted in the wrong department.** Their openings were recorded under "
        "a team that the 2024 reorganization had already retired, and its successor is not "
        f"recorded.{detail} Check this before acting on a department close to "
        f"{THRESHOLD_DAYS} days."
    )
