"""On a real build, the dashboard's arithmetic must equal Cube's own measures."""

from collections.abc import Callable
from pathlib import Path

import pandas as pd
import pytest
from attrition_monthly import MONTHS_SHOWN, by_department
from attrition_rates import QUERY, VIEW, select, to_frame, trailing
from streamlit.testing.v1 import AppTest

APP = Path(__file__).parents[1] / "app.py"
CUBE_NAMES = {"department": "department_name", "level": "job_level", "location": "location_name"}


def test_windows_and_filters_match_cube(cube_query: Callable[[dict], list[dict]]) -> None:
    """The whole company, one department and a small group, at several dates."""
    data = to_frame(cube_query(QUERY))
    months = sorted(data["month"].unique())
    smallest = data.groupby(["department", "level", "location"])["headcount"].sum().idxmin()
    filters = [
        {},
        {"department": [data["department"].iloc[0]]},
        dict(zip(CUBE_NAMES, ([value] for value in smallest), strict=True)),
    ]
    measures = ("exits", "headcount", "attrition_rate", "voluntary_attrition_rate")

    compared = 0
    for chosen in filters:
        figures = trailing(select(data, chosen), months).set_index("month")
        for end in (months[11], months[30], months[-1]):
            start = pd.Timestamp(end) - pd.DateOffset(months=11)
            last_day = pd.Timestamp(end) + pd.offsets.MonthEnd(0)
            served = cube_query(
                {
                    "measures": [f"{VIEW}.{name}" for name in measures],
                    "timeDimensions": [
                        {
                            "dimension": f"{VIEW}.month",
                            "dateRange": [f"{start:%Y-%m-%d}", f"{last_day:%Y-%m-%d}"],
                        }
                    ],
                    "filters": [
                        {
                            "member": f"{VIEW}.{CUBE_NAMES[column]}",
                            "operator": "equals",
                            "values": values,
                        }
                        for column, values in chosen.items()
                    ],
                }
            )[0]
            mine = figures.loc[end]
            if served[f"{VIEW}.headcount"] is None:
                assert pd.isna(mine["rate"])
                continue
            expected = [float(served[f"{VIEW}.{name}"] or 0) for name in measures]
            columns = ["exits", "headcount", "rate", "voluntary_rate"]
            assert mine[columns].tolist() == pytest.approx(expected), (chosen, end)
            compared += 1
    assert compared >= 6


def test_monthly_rates_match_cube(cube_query: Callable[[dict], list[dict]]) -> None:
    """Every department and month shown has the exits, headcount and rate Cube gives it."""
    data = to_frame(cube_query(QUERY))
    months = sorted(data["month"].unique())
    figures = by_department(data, months).set_index(["department", "month"])
    names = ("voluntary_exits", "headcount", "voluntary_attrition_rate")
    served = cube_query(
        {
            "measures": [f"{VIEW}.{name}" for name in names],
            "dimensions": [f"{VIEW}.department_name"],
            "timeDimensions": [{"dimension": f"{VIEW}.month", "granularity": "month"}],
        }
    )

    compared = 0
    for row in served:
        month = pd.Timestamp(row[f"{VIEW}.month.month"])
        if month not in months[-MONTHS_SHOWN:]:
            continue
        mine = figures.loc[(str(row[f"{VIEW}.department_name"]), month)]
        exits, headcount, rate = (row[f"{VIEW}.{name}"] for name in names)
        assert mine["voluntary"] == float(exits or 0)
        assert mine["headcount"] == float(headcount or 0)
        assert pd.isna(mine["rate"]) if rate is None else mine["rate"] == pytest.approx(float(rate))
        compared += 1
    assert compared >= MONTHS_SHOWN
    assert compared == (figures[["voluntary", "headcount"]].sum(axis=1) > 0).sum()


def test_page_draws_on_the_served_data(cube_query: Callable[[dict], list[dict]]) -> None:
    """``cube_query`` skips the test without Cube; the page finds it the same way."""
    at = AppTest.from_file(str(APP), default_timeout=60).run()

    assert not at.exception
    assert len(at.metric) == 4
    assert not at.info
