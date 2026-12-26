"""Chart specifications for the time to hire dashboard."""

import altair as alt
import pandas as pd

# Plain and highlighted bars, stepped for each theme; validated for colour-blind separation.
COLOURS = {"light": ["#257de0", "#f47230"], "dark": ["#338ced", "#e76624"]}
SURFACES = {"light": "#ffffff", "dark": "#0e1117"}
CELLS = {"light": "#f0f2f6", "dark": "#262730"}
INK = {"light": "#1f2328", "dark": "#fafafa"}


def _offers(number: int) -> str:
    return f"{number:,} offer{'' if number == 1 else 's'}"


def comparison(
    groups: pd.DataFrame, title: str, top: float, theme: str, threshold: float | None = None
) -> alt.LayerChart:
    """Bars of each group's median, with the median and number of offers in a column beside them.

    Args:
        groups: What ``time_to_hire_medians.by_group`` returns.
        title: What the groups are.
        top: Longest median on the page, so that every chart has the same scale.
        theme: ``light`` or ``dark``.
        threshold: Days to draw a line at. Groups over it get another colour and a triangle, so
            that the mark does not rely on colour. Leave it out to mark nothing.
    """
    marked = groups["over"] & (threshold is not None)
    bars = groups.assign(
        marked=marked,
        label=[
            f"{'▲ ' if over else ''}{median:g} days · {_offers(offers)}"
            for median, offers, over in zip(groups["median"], groups["offers"], marked, strict=True)
        ],
    )
    base = alt.Chart(bars, title=title).encode(
        y=alt.Y(
            "group:N",
            sort=list(groups["group"]),
            title=None,
            axis=alt.Axis(labelLimit=200, ticks=False, domain=False),
        ),
        x=alt.X(
            "median:Q",
            title="Median days",
            scale=alt.Scale(domain=[0, top * 1.6], nice=False),
            axis=alt.Axis(grid=False),
        ),
        tooltip=[
            alt.Tooltip("group:N", title=title),
            alt.Tooltip("median:Q", title="Median days", format=".1f"),
            alt.Tooltip("offers:Q", title="Accepted offers", format=","),
        ],
    )
    plain, highlight = COLOURS[theme]
    colour = alt.condition("datum.marked", alt.value(highlight), alt.value(plain))
    layers = [
        base.mark_bar(size=18, cornerRadiusEnd=4).encode(color=colour),
        # In a column past the longest bar, where the line at the threshold cannot cross them.
        base.mark_text(align="left", dx=6, color=INK[theme]).encode(
            x=alt.datum(top), text="label:N"
        ),
    ]
    if threshold is not None:
        line = alt.Chart(pd.DataFrame({"days": [threshold]})).mark_rule(
            color=INK[theme], strokeDash=[4, 4]
        )
        layers.insert(1, line.encode(x="days:Q"))
    return alt.layer(*layers).properties(height=alt.Step(32))


def monthly_grid(months: pd.DataFrame, theme: str) -> alt.LayerChart:
    """Months by department: the median, with the number of offers under it.

    Args:
        months: What ``time_to_hire_medians.by_month`` returns.
        theme: ``light`` or ``dark``.
    """
    cells = months.assign(
        label=months["month"].dt.strftime("%b %Y"),
        median_text=["–" if pd.isna(median) else f"{median:g}" for median in months["median"]],
        offers_text=[_offers(offers) if offers else "" for offers in months["offers"]],
    )
    base = alt.Chart(cells).encode(
        x=alt.X(
            "department:N",
            title=None,
            axis=alt.Axis(orient="top", labelAngle=0, labelLimit=200, ticks=False, domain=False),
        ),
        y=alt.Y(
            "label:O",
            sort=list(cells["label"].unique()),
            title=None,
            axis=alt.Axis(ticks=False, domain=False),
        ),
        tooltip=[
            alt.Tooltip("department:N", title="Department"),
            alt.Tooltip("label:N", title="Month accepted"),
            alt.Tooltip("median:Q", title="Median days", format=".1f"),
            alt.Tooltip("offers:Q", title="Accepted offers"),
        ],
    )
    rects = base.mark_rect(
        color=CELLS[theme], stroke=SURFACES[theme], strokeWidth=2, cornerRadius=4
    )
    medians = base.mark_text(dy=-6, fontSize=13, color=INK[theme]).encode(text="median_text:N")
    offers = base.mark_text(dy=9, fontSize=10, color=INK[theme]).encode(text="offers_text:N")
    return (rects + medians + offers).properties(height=alt.Step(38))
