# Time to hire dashboard

Median days from a requisition opening to the candidate accepting the offer, by month and
department, and by department, job family and location, for the recruiting leads' weekly meeting
and the Q1 recruiting plan. Marks departments whose median is above 45 days.

From the repository root, run the pipeline, start Cube and, in a second terminal, the app:

```sh
uv run python analytics-platform/scripts/pipeline.py run
uv run python analytics-platform/scripts/pipeline.py serve
uv run python -m streamlit run business-intelligence/dashboards/hr/time_to_hire/app.py
```

The app opens only on the machine that runs it. A recruiting analyst runs it and shares their
screen in the meeting.

## Definitions

- **Median time to hire** is Cube's `median_days_open_to_accept`: calendar days, over every accepted
  offer, including people who never started. It is not `time_to_hire_days`, which is an average from
  the application to the first day of work.
- **Month** is the month the offer was accepted.
- **Warning:** a department's median over all the months chosen is above 45 days. Exactly 45 is not
  marked. Single months in the grid are not marked, nor are job families and locations.
- **Months to choose:** all months, the last 3, 6 or 12, or one year, quarter or month. Medians
  cannot be combined, so Cube works out each of these when the page opens. Other ranges are not
  offered: they would need a query on each choice, which the [app rules](../../../CLAUDE.md) forbid.
  The last months end with the latest month that has an accepted offer.

## Hires that may count in the wrong department

The page warns about 39 of the 1,249 accepted offers. Their requisitions were opened on or after
2024-04-01, when the reorganization took effect, under a team it had retired. Nothing records which
team replaced it, so they stay in the retired team's department.

This matters most for Field Services. Its median over all months is 46.5 days, but exactly 45, and
so not marked, without the 7 of these hires counted there.

The number and the date the data runs to are constants in `time_to_hire_medians.py`, because the
`hiring` view has neither. They hold for the 2026-11-30 snapshot. If the number of accepted offers
differs, the page says that the affected hires have not been counted. After a refresh, or once
successors are saved with the org mapping tool, count them again with the query in
`tests/test_time_to_hire_build.py` and update the constants. Saving successors leaves the number of
offers unchanged, so the page cannot notice that by itself.
