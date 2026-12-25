"""On a real build, the counts agree with each other and with what the dashboard is served."""

from collections.abc import Callable
from pathlib import Path

import pandas as pd
from exit_count_analysis import run

VIEW = "workforce_overview"


def test_every_layer_holds_the_exits_hr_recorded(build_dir: Path) -> None:
    """Nothing is lost or counted twice between HR's records and the dashboard's source."""
    counts = run(build_dir / "published")["checks"].set_index("check")["count"]

    assert counts["HR records: exits"] > 0
    assert counts["Published exits table"] == counts["HR records: exits"]
    assert counts["Dashboard source: exits, months added up"] == counts["HR records: exits"]


def test_months_match_what_the_dashboard_is_served(
    build_dir: Path, cube_query: Callable[[dict], list[dict]]
) -> None:
    """A month's own exits and its 12-month exits are the shared metric's figures."""
    names = ("exits", "voluntary_exits")

    def served(first: pd.Timestamp, last: pd.Timestamp) -> list[int]:
        end = last + pd.offsets.MonthEnd(0)
        row = cube_query(
            {
                "measures": [f"{VIEW}.{name}" for name in names],
                "timeDimensions": [
                    {
                        "dimension": f"{VIEW}.month",
                        "dateRange": [f"{first:%Y-%m-%d}", f"{end:%Y-%m-%d}"],
                    }
                ],
            }
        )[0]
        return [int(row[f"{VIEW}.{name}"] or 0) for name in names]

    for row in run(build_dir / "published")["months"].itertuples():
        assert served(row.month, row.month) == [row.exits, row.voluntary_exits]
        year = served(row.month - pd.DateOffset(months=11), row.month)
        assert year[0] == row.exits_12_months
