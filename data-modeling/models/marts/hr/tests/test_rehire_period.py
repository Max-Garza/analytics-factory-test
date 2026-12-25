"""The linked employment records must agree with the HR system's own records."""

import duckdb


def test_status_and_periods_match_the_raw_records(warehouse: duckdb.DuckDBPyConnection) -> None:
    """Compare every pair of raw records, a different route from the model's grouping."""
    rows = warehouse.execute(
        """
        with record as (
            select
                employee.employee_id,
                employee.hire_date,
                termination.termination_date,
                lower(trim(employee.first_name)) || '|' || lower(trim(employee.last_name)) as name,
                nullif(lower(trim(employee.personal_email)), '') as email
            from raw_hris.employee as employee
            left join raw_hris.termination as termination using (employee_id)
        ),
        pair as (
            select
                one.employee_id,
                coalesce(one.name = other.name and one.email = other.email, false) as same_both,
                one.hire_date <= coalesce(other.termination_date, date '9999-12-31')
                and other.hire_date <= coalesce(one.termination_date, date '9999-12-31')
                    as is_overlapping
            from record as one
            inner join record as other
                on
                    one.employee_id != other.employee_id
                    and (one.name = other.name or one.email = other.email)
        ),
        expected as (
            select
                pair.employee_id,
                bool_or(same_both) as has_match,
                bool_or(same_both and is_overlapping) as has_overlap
            from pair
            group by pair.employee_id
        )
        select employee_id, actual.match_status
        from expected
        full join main_marts.fct_rehire_period as actual using (employee_id)
        left join record using (employee_id)
        where
            expected.has_match is null
            or actual.match_status is null
            or (actual.match_status = 'confirmed' and (not has_match or has_overlap))
            or (actual.match_status = 'to_check' and has_match and not has_overlap)
            or actual.hire_date is distinct from record.hire_date
            or actual.termination_date is distinct from record.termination_date
        """
    ).fetchall()

    assert rows == []


def test_confirmed_people_have_several_periods_and_others_stand_alone(
    warehouse: duckdb.DuckDBPyConnection,
) -> None:
    """A confirmed key groups at least two records; a record to check is never merged."""
    people = warehouse.execute(
        """
        select count(*), count(distinct match_status), min(match_status)
        from main_marts.fct_rehire_period
        group by person_key
        """
    ).fetchall()

    assert any(status == "confirmed" for _, _, status in people)
    assert all(
        statuses == 1 and (records > 1 if status == "confirmed" else records == 1)
        for records, statuses, status in people
    )
