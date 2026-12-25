-- Every employment record that belongs, or may belong, to someone with more than one.
select
    employee_id,
    first_name,
    last_name,
    hire_date,
    termination_date,
    person_key,
    match_status = 'confirmed' as is_confirmed
from fct_rehire_period
order by employee_id
