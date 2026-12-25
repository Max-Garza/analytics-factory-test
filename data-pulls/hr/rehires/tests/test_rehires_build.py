"""On a real build, every rehire is on the list once, and no doubtful record is lost."""

from pathlib import Path

import duckdb
from analytics_data.published import connect
from rehires_pull import read_periods
from rehires_rules import STILL_EMPLOYED, check_table, is_within_snapshot, rehire_table

# Recomputed from the HR system's own tables, not from the mart the pull reads.
RECORDS = """
    with record as (
        select
            employee.employee_id,
            employee.hire_date,
            termination.termination_date,
            lower(trim(employee.first_name)) || '|' || lower(trim(employee.last_name)) as name,
            nullif(lower(trim(employee.personal_email)), '') as email
        from raw_hris.employee as employee
        left join raw_hris.termination as termination using (employee_id)
    )
"""


def test_list_matches_the_raw_hr_records(build_dir: Path) -> None:
    """Each person has all of their periods on one row, and nobody is missing."""
    with connect(build_dir / "published") as connection:
        table = rehire_table(read_periods(connection))
    with duckdb.connect(str(build_dir / "warehouse.duckdb"), read_only=True) as warehouse:
        groups = warehouse.execute(
            RECORDS
            + """
            select list((employee_id, hire_date, termination_date) order by hire_date)
            from record
            where email is not null
            group by name, email
            having count(*) > 1
            """
        ).fetchall()
    expected = set()
    for (periods,) in groups:
        if all(
            earlier[2] and earlier[2] < later[1]
            for earlier, later in zip(periods, periods[1:], strict=False)
        ):
            cells = [
                cell
                for employee_id, hired, left in periods
                for cell in (employee_id, str(hired), str(left) if left else STILL_EMPLOYED)
            ]
            expected.add(tuple(cells))
    listed = [tuple(cell for cell in row[2:] if cell) for row in table.rows]

    assert listed
    assert len(listed) == len(set(listed))
    assert set(listed) == expected


def test_every_possible_match_is_in_one_of_the_files(build_dir: Path) -> None:
    """Any record that shares a name or a home email with another must be somewhere."""
    with connect(build_dir / "published") as connection:
        periods = read_periods(connection)
    with duckdb.connect(str(build_dir / "warehouse.duckdb"), read_only=True) as warehouse:
        expected = {
            row[0]
            for row in warehouse.execute(
                RECORDS
                + """
                select one.employee_id
                from record as one
                inner join record as other
                    on
                        one.employee_id != other.employee_id
                        and (one.name = other.name or one.email = other.email)
                """
            ).fetchall()
        }
    on_list = {cell for row in rehire_table(periods).rows for cell in row[2::3] if cell}
    to_check = {row[2] for row in check_table(periods).rows}

    assert on_list | to_check == expected
    assert is_within_snapshot(periods)
