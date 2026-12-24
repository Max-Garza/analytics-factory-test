-- Everyone hired from hired_from to hired_to whose last day was at most max_days after their first,
-- with the job and department they joined. No names. Only a hire without an exit drops a person:
-- the other joins keep them, with the missing detail empty.
with joined as (
    select
        employee_id,
        org_unit_code,
        job_code
    from fct_job_assignment
    -- The codes only make the choice repeatable, should two states start on the same first day.
    qualify row_number() over (
        partition by employee_id order by effective_date, org_unit_code, job_code
    ) = 1
)

select
    employee.employee_id,
    employee.hire_date,
    termination.termination_date,
    job.job_title,
    unit.department_name,
    termination.termination_type
from dim_employee as employee
inner join fct_termination as termination on employee.employee_id = termination.employee_id
left join joined on employee.employee_id = joined.employee_id
left join dim_org_unit as unit on joined.org_unit_code = unit.org_unit_code
left join dim_job as job on joined.job_code = job.job_code
where
    employee.hire_date between getvariable('hired_from') and getvariable('hired_to')
    and date_diff('day', employee.hire_date, termination.termination_date)
    <= getvariable('max_days')
order by employee.employee_id
