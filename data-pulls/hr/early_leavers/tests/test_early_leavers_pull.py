"""The pull's rules, and its query over a few made-up records."""

import csv
from datetime import date
from pathlib import Path

import duckdb
import pytest
from early_leavers_pull import main, run
from early_leavers_rules import hire_window, output_file


def test_hire_window_is_the_whole_year() -> None:
    """Both ends are included."""
    assert hire_window() == (date(2025, 1, 1), date(2025, 12, 31))


def test_output_goes_beside_the_published_data() -> None:
    """In a folder that git ignores."""
    assert output_file(Path("data/published")) == Path("data/pulls/early_leavers_2025.csv")


@pytest.fixture
def published(tmp_path: Path) -> Path:
    """Records that sit on each side of every rule.

    E1 left exactly 90 days after the first day of the year; E2 a day too late. E3 was hired on the
    last day of the year and left in the next; E4 and E5 were hired a day outside the year. E6 is
    still employed. E7 changed job and department before leaving. E8 has no job state, and E9 one
    with codes that match nothing. E10 left on the first day.
    """
    folder = tmp_path / "published"
    folder.mkdir()
    marts = {
        "dim_employee": """select * from (values
            ('E1', date '2025-01-01'), ('E2', date '2025-01-01'), ('E3', date '2025-12-31'),
            ('E4', date '2024-12-31'), ('E5', date '2026-01-01'), ('E6', date '2025-05-01'),
            ('E7', date '2025-05-01'), ('E8', date '2025-05-01'), ('E9', date '2025-05-01'),
            ('E10', date '2025-05-01')
        ) as t (employee_id, hire_date)""",
        "fct_termination": """select * from (values
            ('E1', date '2025-04-01', 'voluntary'), ('E2', date '2025-04-02', 'voluntary'),
            ('E3', date '2026-03-31', 'involuntary'), ('E4', date '2025-01-10', 'voluntary'),
            ('E5', date '2026-01-10', 'voluntary'), ('E7', date '2025-07-01', 'voluntary'),
            ('E8', date '2025-06-01', 'voluntary'), ('E9', date '2025-06-01', 'voluntary'),
            ('E10', date '2025-05-01', 'involuntary')
        ) as t (employee_id, termination_date, termination_type)""",
        "fct_job_assignment": """select * from (values
            ('E7', date '2025-06-01', 'B', 'J2'), ('E7', date '2025-05-01', 'A', 'J1'),
            ('E1', date '2025-01-01', 'A', 'J1'), ('E2', date '2025-01-01', 'A', 'J1'),
            ('E3', date '2025-12-31', 'B', 'J2'), ('E4', date '2024-12-31', 'A', 'J1'),
            ('E5', date '2026-01-01', 'A', 'J1'), ('E6', date '2025-05-01', 'A', 'J1'),
            ('E9', date '2025-05-01', 'X', 'J9'), ('E10', date '2025-05-01', 'A', 'J1')
        ) as t (employee_id, effective_date, org_unit_code, job_code)""",
        "dim_job": """select * from (values ('J1', 'Analyst'), ('J2', 'Lead'))
            as t (job_code, job_title)""",
        "dim_org_unit": """select * from (values ('A', 'Delivery'), ('B', 'Finance'))
            as t (org_unit_code, department_name)""",
    }
    for name, sql in marts.items():
        duckdb.sql(sql).write_parquet(str(folder / f"{name}.parquet"))
    return folder


def pulled(published: Path) -> dict[str, dict[str, str]]:
    """The pull's rows by employee ID, which may not repeat."""
    target, count = run(published)
    with target.open(encoding="utf-8", newline="") as file:
        rows = {row["employee_id"]: row for row in csv.DictReader(file)}
    assert len(rows) == count
    return rows


def test_lists_those_hired_in_the_year_who_left_within_90_days(published: Path) -> None:
    """Both ends of the year and exactly 90 days count; missing details drop nobody."""
    assert set(pulled(published)) == {"E1", "E3", "E7", "E8", "E9", "E10"}


def test_columns_hold_the_details_asked_for_and_no_more(published: Path) -> None:
    """In particular, no names."""
    assert pulled(published)["E3"] == {
        "employee_id": "E3",
        "hire_date": "2025-12-31",
        "termination_date": "2026-03-31",
        "job_title": "Lead",
        "department_name": "Finance",
        "termination_type": "involuntary",
    }


def test_job_and_department_are_the_ones_joined(published: Path) -> None:
    """Not the ones the person moved to before leaving."""
    row = pulled(published)["E7"]
    assert (row["job_title"], row["department_name"]) == ("Analyst", "Delivery")


@pytest.mark.parametrize("employee_id", ["E8", "E9"])
def test_missing_job_or_team_leaves_the_detail_empty(published: Path, employee_id: str) -> None:
    """The person stays on the list, with the rest filled in."""
    row = pulled(published)[employee_id]
    assert (row["job_title"], row["department_name"]) == ("", "")
    assert row["termination_type"] == "voluntary"


def test_no_early_leavers_still_writes_the_columns(published: Path) -> None:
    """An empty result is a file with a header."""
    duckdb.sql("select 'E1' as employee_id, date '2020-01-01' as hire_date").write_parquet(
        str(published / "dim_employee.parquet")
    )

    target, count = run(published)

    assert count == 0
    assert target.read_text(encoding="utf-8").startswith("employee_id,hire_date,")


def test_nothing_published_fails_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The command says why."""
    empty = tmp_path / "published"
    empty.mkdir()
    monkeypatch.setenv("ANALYTICS_PUBLISHED", str(empty))

    assert main([]) == 1

    assert "Pull failed" in capsys.readouterr().err
    assert not (tmp_path / "pulls").exists()


def test_arguments_are_refused(capsys: pytest.CaptureFixture[str]) -> None:
    """The year and the number of days are what the request settled."""
    assert main(["--year", "2024"]) == 2
    assert "no arguments" in capsys.readouterr().err
