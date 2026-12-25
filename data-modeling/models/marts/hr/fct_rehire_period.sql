-- One row per employment record that belongs, or may belong, to someone with more than one. A
-- rehire gets a new employee ID, so records are linked on name and home email instead.
with records as (
    select
        employee.employee_id,
        employee.first_name,
        employee.last_name,
        employment.hire_date,
        employment.termination_date,
        nullif(lower(trim(employee.first_name)), '') as first_name_key,
        nullif(lower(trim(employee.last_name)), '') as last_name_key,
        nullif(lower(trim(employee.personal_email)), '') as email_key
    from {{ ref('stg_hris__employee') }} as employee
    inner join {{ ref('int_employment') }} as employment
        on employee.employee_id = employment.employee_id
),

compared as (
    select
        *,
        first_name_key is not null and last_name_key is not null as has_name,
        count(*) over (partition by first_name_key, last_name_key) as same_name_records,
        count(*) over (partition by email_key) as same_email_records,
        count(*) over (partition by first_name_key, last_name_key, email_key) as same_both_records,
        first_value(employee_id) over (
            partition by first_name_key, last_name_key, email_key
            order by hire_date, employee_id
        ) as first_employee_id,
        -- Someone still employed has no last day, so any later record overlaps theirs.
        coalesce(
            lead(hire_date) over (
                partition by first_name_key, last_name_key, email_key
                order by hire_date, employee_id
            ) <= coalesce(termination_date, date '9999-12-31'),
            false
        ) as overlaps_next
    from records
),

classified as (
    select
        *,
        -- One overlap puts all of these records in doubt, so none of them is linked.
        has_name
        and email_key is not null
        and same_both_records > 1
        and not bool_or(overlaps_next) over (
            partition by first_name_key, last_name_key, email_key
        ) as is_confirmed
    from compared
)

select
    employee_id,
    first_name,
    last_name,
    hire_date,
    termination_date,
    case when is_confirmed then first_employee_id else employee_id end as person_key,
    case when is_confirmed then 'confirmed' else 'to_check' end as match_status
from classified
where
    is_confirmed
    or (has_name and same_name_records > 1)
    or (email_key is not null and same_email_records > 1)
