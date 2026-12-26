"""Each metric Cube serves must equal the same calculation on the marts."""

from collections.abc import Callable

import duckdb
import pytest

YEAR = ["2025-01-01", "2025-12-31"]
WORKFORCE = (
    "headcount",
    "hires",
    "exits",
    "voluntary_exits",
    "involuntary_exits",
    "attrition_rate",
    "voluntary_attrition_rate",
)
HIRING = ("count", "offers", "offer_acceptance_rate", "time_to_hire_days")
# Each grouping: the Cube member and the mart expression it stands for.
GROUPS = {
    "everything": (None, "'all'"),
    "org unit": ("org_unit_name", "org_unit.org_unit_name"),
    "job": ("job_title", "job.job_title"),
    "location": ("location_name", "location.location_name"),
}
# The groupings the median time to hire is asked for by.
MEDIAN_GROUPS = GROUPS | {
    "department": ("department_name", "org_unit.department_name"),
    "job family": ("job_family", "job.job_family"),
}
JOINS = """
    left join main_marts.dim_org_unit as org_unit on fact.org_unit_code = org_unit.org_unit_code
    left join main_marts.dim_job as job on fact.job_code = job.job_code
    left join main_marts.dim_location as location
        on fact.location_code = location.location_code
"""


def by_group(rows: list[dict], view: str, member: str | None, measures: tuple) -> dict:
    """Key Cube's rows by group, with numbers as floats."""
    return {
        (row[f"{view}.{member}"] if member else "all"): [
            None if row[f"{view}.{name}"] is None else float(row[f"{view}.{name}"])
            for name in measures
        ]
        for row in rows
    }


def close(actual: dict, expected: list[tuple]) -> None:
    """Assert both hold the same groups and figures."""
    wanted = {row[0]: list(row[1:]) for row in expected}
    assert actual.keys() == wanted.keys()
    for group, figures in wanted.items():
        assert actual[group] == pytest.approx(figures), group


@pytest.mark.parametrize("grouping", GROUPS)
def test_workforce_metrics_match_the_marts(
    grouping: str, cube_query: Callable, warehouse: duckdb.DuckDBPyConnection
) -> None:
    """A year's figures agree for every group."""
    member, column = GROUPS[grouping]
    rows = cube_query(
        {
            "measures": [f"workforce_overview.{name}" for name in WORKFORCE],
            "dimensions": [f"workforce_overview.{member}"] if member else [],
            "timeDimensions": [{"dimension": "workforce_overview.month", "dateRange": YEAR}],
        }
    )
    expected = warehouse.execute(
        f"""
        with totals as (
            select
                {column} as grouping,
                count(*) filter (where fact.is_active_at_month_end)
                / count(distinct fact.month_start) as headcount,
                count(*) filter (where fact.is_hire) as hires,
                count(*) filter (where fact.is_exit) as exits,
                count(*) filter (where fact.is_voluntary_exit) as voluntary
            from main_marts.fct_employee_month as fact
            {JOINS}
            where fact.month_start between date '{YEAR[0]}' and date '{YEAR[1]}'
            group by 1
        )
        select
            grouping, headcount, hires, exits, voluntary, exits - voluntary,
            exits / nullif(headcount, 0), voluntary / nullif(headcount, 0)
        from totals
        """
    ).fetchall()

    close(by_group(rows, "workforce_overview", member, WORKFORCE), expected)


def test_headcount_by_month_is_the_month_end_count(
    cube_query: Callable, warehouse: duckdb.DuckDBPyConnection
) -> None:
    """Grouped by month, the average is the exact figure."""
    rows = cube_query(
        {
            "measures": ["workforce_overview.headcount"],
            "timeDimensions": [
                {
                    "dimension": "workforce_overview.month",
                    "granularity": "month",
                    "dateRange": YEAR,
                }
            ],
        }
    )
    actual = {
        row["workforce_overview.month.month"][:10]: float(row["workforce_overview.headcount"])
        for row in rows
    }
    expected = warehouse.execute(
        f"""
        select
            cast(month_start as varchar),
            count(*) filter (where is_active_at_month_end)
        from main_marts.fct_employee_month
        where month_start between date '{YEAR[0]}' and date '{YEAR[1]}'
        group by 1
        """
    ).fetchall()

    assert actual == dict(expected)


@pytest.mark.parametrize("grouping", GROUPS)
def test_hiring_metrics_match_the_marts(
    grouping: str, cube_query: Callable, warehouse: duckdb.DuckDBPyConnection
) -> None:
    """Applications, offers, acceptance and time to hire agree for every group."""
    member, column = GROUPS[grouping]
    rows = cube_query(
        {
            "measures": [f"hiring.{name}" for name in HIRING],
            "dimensions": [f"hiring.{member}"] if member else [],
            "timeDimensions": [{"dimension": "hiring.applied_month", "dateRange": YEAR}],
        }
    )
    expected = warehouse.execute(
        f"""
        select
            {column},
            count(*),
            count(fact.offer_extended_at),
            count(fact.offer_accepted_at)
            / nullif(count(fact.offer_accepted_at) + count(fact.offer_declined_at), 0),
            avg(fact.days_to_hire)
        from main_marts.fct_application as fact
        {JOINS}
        where fact.applied_month between date '{YEAR[0]}' and date '{YEAR[1]}'
        group by 1
        """
    ).fetchall()

    close(by_group(rows, "hiring", member, HIRING), expected)


@pytest.mark.parametrize("months", [YEAR, None], ids=["a year", "all months"])
@pytest.mark.parametrize("grouping", MEDIAN_GROUPS)
def test_median_time_to_hire_covers_every_accepted_offer(
    grouping: str,
    months: list[str] | None,
    cube_query: Callable,
    warehouse: duckdb.DuckDBPyConnection,
) -> None:
    """Over several months it is the median of all their offers, worked out from the dates."""
    member, column = MEDIAN_GROUPS[grouping]
    measures = ("median_days_open_to_accept", "offers_accepted")
    query = {
        "measures": [f"hiring.{name}" for name in measures],
        "dimensions": [f"hiring.{member}"] if member else [],
    }
    accepted = "fact.offer_accepted_at is not null"
    if months:
        query["timeDimensions"] = [
            {"dimension": "hiring.offer_accepted_month", "dateRange": months}
        ]
        accepted += (
            f" and cast(fact.offer_accepted_at as date) between date '{months[0]}'"
            f" and date '{months[1]}'"
        )
    else:
        query["filters"] = [{"member": "hiring.offer_accepted_month", "operator": "set"}]
    expected = warehouse.execute(
        f"""
        select
            {column},
            median(cast(fact.offer_accepted_at as date) - fact.requisition_opened_date),
            count(*)
        from main_marts.fct_application as fact
        {JOINS}
        where {accepted}
        group by 1
        """
    ).fetchall()

    assert expected
    close(by_group(cube_query(query), "hiring", member, measures), expected)


def test_median_time_to_hire_by_month_of_acceptance(
    cube_query: Callable, warehouse: duckdb.DuckDBPyConnection
) -> None:
    """Each offer counts in its month of acceptance; the rest have no month and no median."""
    rows = cube_query(
        {
            "measures": ["hiring.median_days_open_to_accept"],
            "timeDimensions": [
                {"dimension": "hiring.offer_accepted_month", "granularity": "month"}
            ],
        }
    )
    actual = {
        month and month[:10]: None if median is None else float(median)
        for month, median in (
            (
                row["hiring.offer_accepted_month.month"],
                row["hiring.median_days_open_to_accept"],
            )
            for row in rows
        )
    }
    expected = warehouse.execute(
        """
        select
            strftime(offer_accepted_at, '%Y-%m-01'),
            median(cast(offer_accepted_at as date) - requisition_opened_date)
                filter (where offer_accepted_at is not null)
        from main_marts.fct_application
        group by 1
        """
    ).fetchall()

    assert None in actual
    assert actual == dict(expected)
