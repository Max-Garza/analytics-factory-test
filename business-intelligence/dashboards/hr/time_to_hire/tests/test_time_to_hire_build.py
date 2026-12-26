"""On a real build, every figure must equal one worked out from the marts' dates."""

from collections.abc import Callable
from pathlib import Path

import duckdb
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest
from time_to_hire_medians import (
    RETIRED_TEAM_HIRES,
    SNAPSHOT_OFFERS,
    by_group,
    by_month,
    load_figures,
    month_range,
    periods,
)

APP = Path(__file__).parents[1] / "app.py"
OFFERS = """
    select
        org_unit.department_name as department,
        job.job_family as family,
        location.location_name as location,
        cast(fact.offer_accepted_at as date) as accepted,
        cast(fact.offer_accepted_at as date) - fact.requisition_opened_date as days,
        org_unit.is_retired and fact.requisition_opened_date >= date '2024-04-01' as affected
    from main_marts.fct_application as fact
    left join main_marts.dim_org_unit as org_unit on fact.org_unit_code = org_unit.org_unit_code
    left join main_marts.dim_job as job on fact.job_code = job.job_code
    left join main_marts.dim_location as location on fact.location_code = location.location_code
    where fact.offer_accepted_at is not null
"""


@pytest.fixture
def offers(warehouse: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Every accepted offer, one row each."""
    frame = warehouse.execute(OFFERS).df()
    frame["accepted"] = pd.to_datetime(frame["accepted"])
    return frame


def expected(offers: pd.DataFrame, by: str) -> dict[str, tuple[float, int]]:
    """Each group's median and number of offers."""
    groups = offers.groupby(by)["days"].agg(["median", "size"])
    return {name: (row["median"], row["size"]) for name, row in groups.iterrows()}


def test_every_period_matches_the_offers(
    cube_query: Callable[[dict], list[dict]], offers: pd.DataFrame
) -> None:
    """Every period and grouping the page offers, and the monthly grid."""
    figures = load_figures(cube_query)
    first, latest = month_range(figures)

    assert first == offers["accepted"].min().to_period("M").start_time
    assert latest == offers["accepted"].max().to_period("M").start_time
    choices = [period for kind in periods(first, latest).values() for period in kind]
    for period in choices:
        end = period.end + pd.offsets.MonthEnd(0)
        within = offers[offers["accepted"].between(period.start, end)]
        for by in ("department", "family", "location"):
            shown = by_group(figures, period, by)
            actual = {
                group: (median, number)
                for group, median, number in zip(
                    shown["group"], shown["median"], shown["offers"], strict=True
                )
            }
            assert actual == expected(within, by), (period.label, by)
    grid = by_month(figures, choices[0])
    assert grid["offers"].sum() == len(offers)
    assert (grid["offers"] == 0).equals(grid["median"].isna())


def test_hires_under_retired_teams_are_counted_right(offers: pd.DataFrame) -> None:
    """Count them again. Only the full snapshot has the numbers the page gives."""
    if len(offers) != SNAPSHOT_OFFERS:
        pytest.skip("the page's numbers are for the full 2026-11-30 snapshot")

    affected = offers[offers["affected"]].groupby("department").size()

    assert affected.to_dict() == RETIRED_TEAM_HIRES


def test_page_draws_on_the_served_data(cube_query: Callable[[dict], list[dict]]) -> None:
    """``cube_query`` skips the test without Cube; the page finds it the same way."""
    at = AppTest.from_file(str(APP), default_timeout=120).run()

    assert not at.exception
    assert not at.info
    assert len(at.dataframe) == 4
