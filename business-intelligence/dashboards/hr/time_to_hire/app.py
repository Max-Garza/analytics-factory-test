"""Time to hire dashboard for the recruiting leads, from Cube.

Start Cube first with ``uv run python analytics-platform/scripts/pipeline.py serve``, then run
``uv run python -m streamlit run business-intelligence/dashboards/hr/time_to_hire/app.py``
"""

from functools import partial

import pandas as pd
import streamlit as st
from analytics_data import cube
from analytics_streamlit.session import load_once
from time_to_hire_charts import comparison, monthly_grid
from time_to_hire_medians import (
    THRESHOLD_DAYS,
    Period,
    by_group,
    by_month,
    coverage_note,
    is_known_snapshot,
    load_figures,
    month_range,
    periods,
    retired_teams_note,
)

LABELS = {"department": "Department", "family": "Job family", "location": "Location"}


def load() -> pd.DataFrame:
    """Ask Cube for every period once per session."""
    with st.spinner("Loading every period…"):
        return load_figures(partial(cube.load, cube.server_url()))


def choose_period(first: pd.Timestamp, latest: pd.Timestamp) -> Period:
    """Let the leads pick the months. All months are chosen at first."""
    choices = periods(first, latest)
    left, right, _ = st.columns([1, 1, 2])
    kind = left.selectbox("Months accepted", list(choices), key="kind")
    options = choices[kind]
    if len(options) == 1:
        return options[0]
    return right.selectbox(
        kind, options, format_func=lambda period: period.label, key=f"period-{kind}"
    )


def show_warnings(departments: pd.DataFrame) -> None:
    """Name the departments over the limit for the months chosen."""
    over = departments[departments["over"]]
    if over.empty:
        st.success(f"No department's median is above {THRESHOLD_DAYS} days.")
        return
    names = ", ".join(
        f"{group} ({median:g})" for group, median in zip(over["group"], over["median"], strict=True)
    )
    st.error(f"▲ **Median above {THRESHOLD_DAYS} days:** {names}")


def main() -> None:
    """Draw the page. Choosing months works on the loaded figures, never by asking Cube again."""
    st.set_page_config(page_title="Time to hire", layout="wide")
    st.title("Time to hire")
    try:
        figures = load_once("figures", load)
    except cube.CubeError as error:
        st.info(
            "Cube did not answer. Start it with "
            "`uv run python analytics-platform/scripts/pipeline.py serve`, then reload this page."
        )
        st.caption(str(error))
        return
    span = month_range(figures)
    if span is None:
        st.info("There are no accepted offers in the data.")
        return

    known = is_known_snapshot(figures)
    st.markdown(
        "Median calendar days from the opening of the requisition to the candidate accepting the "
        f"offer. **{coverage_note(known, span[1])}**"
    )
    st.warning(retired_teams_note(known))

    period = choose_period(*span)
    groups = {by: by_group(figures, period, by) for by in LABELS}
    if groups["department"].empty:
        st.info("No offers were accepted in the months chosen.")
        return
    st.caption(
        f"Offers accepted from {period.start:%B %Y} to {period.end:%B %Y}: "
        f"{groups['department']['offers'].sum():,}. With few offers, one hire can move a median "
        "a lot."
    )

    theme = "dark" if st.context.theme.type == "dark" else "light"
    top = max(THRESHOLD_DAYS, *(frame["median"].max() for frame in groups.values()))
    st.subheader("By department")
    show_warnings(groups["department"])
    st.altair_chart(
        comparison(groups["department"], "Department", top, theme, THRESHOLD_DAYS),
        width="stretch",
    )
    st.caption(
        f"The dashed line is {THRESHOLD_DAYS} days. Only accepted offers count, so a department "
        "whose openings stay unfilled can look faster than it is."
    )

    st.subheader("By job family and location")
    for box, by in zip(st.columns(2), ("family", "location"), strict=True):
        box.altair_chart(comparison(groups[by], LABELS[by], top, theme), width="stretch")

    months = by_month(figures, period)
    st.subheader("By month and department")
    st.caption(
        "Each month's own median, by the month the offer was accepted. A dash means no offer was "
        "accepted. The medians above come from all the offers, not from averaging these."
    )
    st.altair_chart(monthly_grid(months, theme), width="stretch")

    with st.expander("Figures as tables"):
        columns = {
            "median": st.column_config.NumberColumn("Median days", format="%.1f"),
            "offers": st.column_config.NumberColumn("Accepted offers"),
            "month": st.column_config.DateColumn("Month accepted", format="MMM YYYY"),
            "department": "Department",
        }
        for by, label in LABELS.items():
            table = groups[by]
            if by == "department":
                over = st.column_config.CheckboxColumn(f"Above {THRESHOLD_DAYS} days")
            else:
                table, over = table.drop(columns="over"), None
            st.dataframe(
                table, hide_index=True, column_config={**columns, "group": label, "over": over}
            )
        st.dataframe(months, hide_index=True, column_config=columns)


main()
