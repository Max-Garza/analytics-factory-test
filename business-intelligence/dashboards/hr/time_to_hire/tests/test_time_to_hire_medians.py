"""The periods, groupings and notes, on made-up figures."""

import pandas as pd
import pytest
from time_to_hire_medians import (
    ALL,
    COLUMNS,
    DIMENSIONS,
    RETIRED_TEAM_HIRES,
    SNAPSHOT_OFFERS,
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

FIRST, LATEST = pd.Timestamp("2024-12-01"), pd.Timestamp("2026-02-01")
EVERYTHING = Period(ALL, "All months", "All months", FIRST, LATEST)


def frame(*rows: tuple) -> pd.DataFrame:
    """Figures as ``load_figures`` returns them."""
    return pd.DataFrame(rows, columns=COLUMNS)


def test_only_a_median_above_45_is_marked() -> None:
    """Exactly 45 is not marked, and the slowest comes first."""
    figures = frame(
        (ALL, "department", "Exactly", 45.0, 3),
        (ALL, "department", "Above", 45.5, 2),
        (ALL, "location", "Elsewhere", 90.0, 1),
        ("month 2026-02", "department", "Exactly", 99.0, 1),
    )

    result = by_group(figures, EVERYTHING, "department")

    assert result["group"].tolist() == ["Above", "Exactly"]
    assert result["over"].tolist() == [True, False]


def test_periods_are_cut_to_the_months_with_data() -> None:
    """Partly covered years and quarters say which months they hold; the newest comes first."""
    choices = periods(FIRST, LATEST)

    assert next(iter(choices)) == "All months"
    assert [period.label for period in choices["Year"]] == ["2026", "2025", "2024"]
    assert [period.label for period in choices["Quarter"]][::5] == ["Q1 2026", "Q4 2024"]
    assert (choices["Year"][0].start, choices["Year"][0].end) == (
        pd.Timestamp("2026-01-01"),
        LATEST,
    )
    assert choices["Quarter"][-1].start == choices["Quarter"][-1].end == FIRST
    assert len(choices["Month"]) == 15
    assert choices["Month"][0].label == "February 2026"
    assert [period.start for period in choices["Latest months"]] == [
        pd.Timestamp("2025-12-01"),
        pd.Timestamp("2025-09-01"),
        pd.Timestamp("2025-03-01"),
    ]


def test_a_month_without_offers_is_empty_and_not_zero() -> None:
    """Every department has every month of the period, newest first."""
    figures = frame(
        ("month 2026-01", "department", "A", 30.0, 2),
        ("month 2025-01", "department", "B", 40.0, 1),
        ("month 2026-01", "location", "Here", 30.0, 2),
    )
    period = Period("last 2", "", "", pd.Timestamp("2026-01-01"), LATEST)

    result = by_month(figures, period)

    assert result["month"].dt.month.tolist() == [2, 2, 1, 1]
    assert result["department"].tolist() == ["A", "B", "A", "B"]
    assert result["offers"].tolist() == [0, 0, 2, 0]
    assert result["median"].isna().tolist() == [True, True, False, True]


def test_loading_asks_for_every_period_and_grouping() -> None:
    """The latest months end with the last month that has an accepted offer."""
    asked = []

    def ask(query: dict) -> list[dict]:
        asked.append(query)
        time = query.get("timeDimensions", [{}])[0]
        row = {
            query["dimensions"][0]: None,
            "hiring.median_days_open_to_accept": "41.5",
            "hiring.offers_accepted": "2",
        }
        if step := time.get("granularity"):
            row[f"hiring.offer_accepted_month.{step}"] = "2026-02-01T00:00:00.000"
        return [row]

    figures = load_figures(ask)

    assert len(asked) == len(figures) == len(DIMENSIONS) * 7
    assert month_range(figures) == (LATEST, LATEST)
    ranges = [
        query["timeDimensions"][0]["dateRange"]
        for query in asked
        if "dateRange" in query.get("timeDimensions", [{}])[0]
    ]
    assert ["2025-12-01", "2026-02-28"] in ranges
    assert set(figures["group"]) == {"Not recorded"}
    assert set(figures["median"]) == {41.5}


def test_no_accepted_offers() -> None:
    """Nothing to show is not a failure."""
    figures = load_figures(lambda query: [])

    assert figures.empty
    assert month_range(figures) is None


@pytest.mark.parametrize(("offers", "known"), [(SNAPSHOT_OFFERS, True), (7, False)])
def test_notes_give_numbers_only_for_the_data_they_were_counted_on(
    offers: int, known: bool
) -> None:
    """Other data gets a warning without a number."""
    figures = frame((ALL, "department", "A", 40.0, offers), (ALL, "location", "B", 40.0, offers))

    assert is_known_snapshot(figures) is known
    assert ("39 of 1,249" in retired_teams_note(known)) is known
    assert "wrong department" in retired_teams_note(known)
    assert ("30 November 2026" in coverage_note(known, LATEST)) is known
    assert sum(RETIRED_TEAM_HIRES.values()) == 39
