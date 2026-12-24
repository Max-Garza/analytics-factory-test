"""Chart specifications for the attrition dashboard."""

import altair as alt
import pandas as pd

TYPES = {"voluntary_rate": "Voluntary", "involuntary_rate": "Involuntary"}
# Blue and orange, stepped for each theme; validated for colour-blind separation.
COLOURS = {"light": ["#257de0", "#f47230"], "dark": ["#338ced", "#e76624"]}
SURFACES = {"light": "#ffffff", "dark": "#0e1117"}
# The monthly grid: plain cells, highlighted cells, and ink that is readable on both.
PLAIN = {"light": "#f0f2f6", "dark": "#262730"}
HIGHLIGHT = {"light": "#fbd38d", "dark": "#7b4a12"}
INK = {"light": "#1f2328", "dark": "#fafafa"}


def _long(figures: pd.DataFrame, keep: list[str]) -> pd.DataFrame:
    """One row per group and exit type, with a fixed order for the two types."""
    long = figures.melt(
        id_vars=[*keep, "headcount", "voluntary", "involuntary"],
        value_vars=list(TYPES),
        var_name="type",
        value_name="value",
    )
    long["exits"] = long["voluntary"].where(long["type"] == "voluntary_rate", long["involuntary"])
    long["order"] = (long["type"] == "involuntary_rate").astype(int)
    long["type"] = long["type"].map(TYPES)
    return long.drop(columns=["voluntary", "involuntary"])


def _colour(theme: str) -> alt.Color:
    """Colour by exit type, the same whatever is filtered."""
    scale = alt.Scale(domain=list(TYPES.values()), range=COLOURS[theme])
    return alt.Color("type:N", scale=scale, legend=alt.Legend(title=None, orient="top"))


def _tooltip(first: alt.Tooltip) -> list[alt.Tooltip]:
    return [
        first,
        alt.Tooltip("type:N", title="Exits"),
        alt.Tooltip("value:Q", title="Rate", format=".1%"),
        alt.Tooltip("exits:Q", title="Exits, 12 months", format=".0f"),
        alt.Tooltip("headcount:Q", title="Average headcount", format=".0f"),
    ]


def trend(figures: pd.DataFrame, theme: str) -> alt.LayerChart:
    """Lines of the voluntary and involuntary rate by month."""
    base = alt.Chart(_long(figures, ["month"])).encode(
        x=alt.X("month:T", title=None),
        y=alt.Y("value:Q", title="Trailing 12-month rate", axis=alt.Axis(format="%")),
        color=_colour(theme),
    )
    # Invisible points much larger than the line, so that hovering is easy.
    hover = base.mark_circle(size=200, opacity=0).encode(
        tooltip=_tooltip(alt.Tooltip("month:T", title="12 months to", format="%b %Y"))
    )
    return (base.mark_line(strokeWidth=2) + hover).properties(height=300)


def comparison(figures: pd.DataFrame, by: str, title: str, top: float, theme: str) -> alt.Chart:
    """Bars of each group's rate, split by exit type, on a shared scale."""
    long = _long(figures, [by])
    return (
        alt.Chart(long, title=title)
        .mark_bar(size=18, stroke=SURFACES[theme], strokeWidth=2)
        .encode(
            y=alt.Y(f"{by}:N", sort=list(figures[by]), title=None, axis=alt.Axis(labelLimit=200)),
            x=alt.X(
                "value:Q",
                title=None,
                scale=alt.Scale(domain=[0, top]),
                axis=alt.Axis(format="%"),
            ),
            color=_colour(theme),
            order="order:Q",
            tooltip=_tooltip(alt.Tooltip(f"{by}:N", title=title)),
        )
        .properties(height=alt.Step(30))
    )


def monthly_grid(figures: pd.DataFrame, theme: str) -> alt.LayerChart:
    """Departments by month: the rate, with voluntary exits and employees under it.

    A cell over the threshold has another fill and a triangle, so that it does not rely on colour.

    Args:
        figures: What ``attrition_monthly.by_department`` returns.
        theme: ``light`` or ``dark``.
    """
    cells = figures.assign(
        label=figures["month"].dt.strftime("%b %y"),
        rate_text=[
            "–" if pd.isna(rate) else f"{'▲ ' if over else ''}{rate:.1%}"
            for rate, over in zip(figures["rate"], figures["over"], strict=True)
        ],
        count_text=[
            f"{exits:.0f} of {people:.0f}"
            for exits, people in zip(figures["voluntary"], figures["headcount"], strict=True)
        ],
    )
    base = alt.Chart(cells).encode(
        x=alt.X(
            "label:O",
            sort=list(cells["label"].unique()),
            title=None,
            axis=alt.Axis(labelAngle=-45, ticks=False, domain=False),
        ),
        y=alt.Y("department:N", title=None, axis=alt.Axis(ticks=False, domain=False)),
        tooltip=[
            alt.Tooltip("department:N", title="Department"),
            alt.Tooltip("month:T", title="Month", format="%b %Y"),
            alt.Tooltip("rate:Q", title="Voluntary rate, month", format=".2%"),
            alt.Tooltip("voluntary:Q", title="Voluntary exits", format=".0f"),
            alt.Tooltip("headcount:Q", title="Employees at month end", format=".0f"),
        ],
    )
    fill = alt.condition("datum.over", alt.value(HIGHLIGHT[theme]), alt.value(PLAIN[theme]))
    rects = base.mark_rect(stroke=SURFACES[theme], strokeWidth=2, cornerRadius=4).encode(color=fill)
    rates = base.mark_text(dy=-7, fontSize=12, color=INK[theme]).encode(text="rate_text:N")
    counts = base.mark_text(dy=9, fontSize=9, color=INK[theme]).encode(text="count_text:N")
    return (rects + rates + counts).properties(height=alt.Step(44))
