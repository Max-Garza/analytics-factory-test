"""On a real build, nobody may be missing from the list, and every detail must be right."""

from pathlib import Path

import duckdb
import pytest
from analytics_data.published import connect
from early_leavers_pull import early_leavers
from early_leavers_rules import HIRE_YEARS


@pytest.mark.parametrize("year", HIRE_YEARS)
def test_list_matches_the_raw_hr_records(build_dir: Path, year: int) -> None:
    """Recomputed from the source tables in the warehouse, not from the marts the pull reads.

    The department is left out: it depends on which successors of retired teams are recorded.
    """
    with connect(build_dir / "published") as connection:
        listed = {
            (employee_id, hired, left, title, kind)
            for employee_id, hired, left, title, _, kind in early_leavers(
                connection, year
            ).fetchall()
        }
    with duckdb.connect(str(build_dir / "warehouse.duckdb"), read_only=True) as warehouse:
        expected = set(
            warehouse.execute(
                """
                select
                    employee.employee_id,
                    employee.hire_date,
                    termination.termination_date,
                    profile.job_title,
                    termination.termination_type
                from raw_hris.employee as employee
                inner join raw_hris.termination as termination using (employee_id)
                left join raw_hris.job_assignment as hire
                    on employee.employee_id = hire.employee_id and hire.change_reason = 'hire'
                left join raw_hris.job_profile as profile on hire.job_code = profile.job_code
                where
                    year(employee.hire_date) = ?
                    and termination.termination_date <= employee.hire_date + 90
                """,
                [year],
            ).fetchall()
        )

    assert listed == expected
