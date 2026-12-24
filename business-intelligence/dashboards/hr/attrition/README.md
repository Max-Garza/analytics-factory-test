# Attrition dashboard

Each month's voluntary attrition rate by department for the last 24 months, and voluntary and
involuntary attrition over the trailing 12 months, by month, department, job level and location.

From the repository root, run the pipeline, start Cube and, in a second terminal, the app:

```sh
uv run python analytics-platform/scripts/pipeline.py run
uv run python analytics-platform/scripts/pipeline.py serve
uv run python -m streamlit run business-intelligence/dashboards/hr/attrition/app.py
```

- A monthly rate is a department's voluntary exits in the month divided by its employees at month
  end, as Cube's `voluntary_attrition_rate` defines it. It is not scaled up to a year.
  Resignations are recorded as voluntary; retirements, ended contracts and dismissals as
  involuntary.
- A monthly rate over 2% is highlighted. The filters do not change the monthly rates, which always
  cover whole departments.
- A trailing rate is the exits in the 12 months ending with the chosen month, divided by average
  headcount over those months, as Cube's attrition measures define it. It starts once a full
  year of data exists.
- The page asks Cube once when opened. Reload it after a new pipeline run.
- A dash means no one matched, which differs from a rate of 0%.
- Departments follow the recorded org unit codes until successors are saved with the org
  mapping tool. Until then the page warns that some people may count in the wrong department;
  remove the note in `app.py` once they are saved.
