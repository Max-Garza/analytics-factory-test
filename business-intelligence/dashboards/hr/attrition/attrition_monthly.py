"""Each month's own voluntary attrition rate by department, as pure functions.

The arithmetic follows Cube's ``voluntary_attrition_rate``: voluntary exits in the month divided by
employees at month end. It is not annualized, unlike the trailing rates in ``attrition_rates``.
"""

from collections.abc import Sequence

import pandas as pd

MONTHS_SHOWN = 24
# Leaders look at a department whose monthly voluntary rate is over this.
THRESHOLD = 0.02


def by_department(frame: pd.DataFrame, months: Sequence[pd.Timestamp]) -> pd.DataFrame:
    """Return each department's voluntary attrition for each of the latest months.

    Args:
        frame: Rows as ``attrition_rates.to_frame`` returns them, for whole departments.
        months: Every month of the data, in order. Only the last ``MONTHS_SHOWN`` are used.

    Returns:
        One row per department and month, in that order: voluntary exits, headcount at month end,
        the rate and whether it is over the threshold. A month without the department has no
        exits, no headcount and an empty rate, which is not the same as a rate of zero.
    """
    shown = list(months)[-MONTHS_SHOWN:]
    recent = frame[frame["month"].isin(shown)]
    grid = pd.MultiIndex.from_product(
        [sorted(recent["department"].unique()), shown], names=["department", "month"]
    )
    figures = (
        recent.groupby(["department", "month"])[["voluntary", "headcount"]]
        .sum()
        .reindex(grid, fill_value=0.0)
    )
    figures["rate"] = figures["voluntary"] / figures["headcount"].where(figures["headcount"] > 0)
    figures["over"] = figures["rate"] > THRESHOLD
    return figures.reset_index()
