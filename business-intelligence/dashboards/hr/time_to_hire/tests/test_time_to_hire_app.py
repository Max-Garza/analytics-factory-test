"""The page, with a stand-in for Cube."""

from pathlib import Path

import pytest
from analytics_data import cube
from streamlit.testing.v1 import AppTest

APP = Path(__file__).parents[1] / "app.py"


def answer(query: dict) -> list[dict]:
    """Department A is slow overall but fast in single periods; B is always at the limit."""
    time = query.get("timeDimensions", [{}])[0]
    slow = 60 if not time else 30
    rows = []
    for group, median in (("A", slow), ("B", 45)):
        row = {
            query["dimensions"][0]: group,
            "hiring.median_days_open_to_accept": str(median),
            "hiring.offers_accepted": "4",
        }
        if step := time.get("granularity"):
            row[f"hiring.offer_accepted_month.{step}"] = "2026-01-01T00:00:00.000"
        rows.append(row)
    return rows


@pytest.fixture
def queries(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    """Answer in place of Cube and record what was asked."""
    asked: list[dict] = []

    def load(url: str, query: dict) -> list[dict]:
        asked.append(query)
        return answer(query)

    monkeypatch.setattr(cube, "load", load)
    return asked


def open_dashboard() -> AppTest:
    """Start a session."""
    return AppTest.from_file(str(APP), default_timeout=60).run()


def test_all_months_come_first_and_choosing_others_does_not_ask_again(queries: list[dict]) -> None:
    """The warning follows the months chosen."""
    at = open_dashboard()
    loaded = len(queries)
    assert not at.exception
    assert at.selectbox(key="kind").value == "All months"
    assert "A (60)" in at.error[0].value
    assert "B (45)" not in at.error[0].value
    assert "wrong department" in at.warning[0].value

    at.selectbox(key="kind").select("Month").run()

    assert not at.exception
    assert not at.error
    assert "No department" in at.success[0].value
    assert len(queries) == loaded


def test_cube_not_running_says_how_to_start_it_and_reloading_retries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The failure is not kept."""

    def refuse(url: str, query: dict) -> list[dict]:
        raise cube.CubeError("cannot reach Cube")

    monkeypatch.setattr(cube, "load", refuse)
    at = open_dashboard()
    assert "pipeline.py serve" in at.info[0].value

    monkeypatch.setattr(cube, "load", lambda url, query: answer(query))

    assert at.run().error


def test_no_accepted_offers_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    """An empty answer is not an error."""
    monkeypatch.setattr(cube, "load", lambda url, query: [])

    at = open_dashboard()

    assert not at.exception
    assert "no accepted offers" in at.info[0].value
