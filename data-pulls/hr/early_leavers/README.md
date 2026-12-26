# Early leavers pull

Everyone hired in 2024 or in 2025 who left within 90 days of their first day at work, one list per
hire year and one row per employment record: ID, hire date, last day, job title, department joined
and whether they left voluntarily. It holds no names. It was made for requests #1 (2025) and #23
(2024), for the recruiting review, and is only for the requester and the recruiting leads.

Run the pipeline first, then from the repository root:

```sh
uv run python data-pulls/hr/early_leavers/early_leavers_pull.py --year 2024
uv run python data-pulls/hr/early_leavers/early_leavers_pull.py --year 2025
```

Without `--year` it lists 2025. Each year's CSV goes to `data/pulls/`, which git ignores. It
identifies people, so nobody outside HR may receive it.

- Hired in a year means a first day at work from 1 January to 31 December of it, so a last day can
  fall in the next year. Someone who returned has a new employee ID, and counts from the day they
  came back.
- Within 90 days means the last day employed is at most 90 days after the first day, so exactly 90
  counts. `tenure_months` in `fct_termination` counts months, so it is not used.
- Every recorded exit counts, whatever its reason. `termination_type` is `voluntary` or
  `involuntary`, the only two types recorded.
- Job title and department are those of the first job state, even if the person moved before
  leaving. Someone without a matching job or team stays on the list with that detail empty.
- The HR records do not say what kind of worker someone is, so everyone with an employment record is
  included; the requester agreed on #2 for 2025 and on #24 for 2024.

## Before using it

- **The 2025 count does not match HR's spreadsheet.** HR's 41 is kept by hand and counts
  differently, so it does not confirm this list. HR will compare employee IDs with the spreadsheet,
  inside HR, before the review.
- **The 2024 count matching HR's 7 does not prove they are the same people.** HR will compare those
  employee IDs with its spreadsheet too, inside HR, before the review.
- A hire recorded under a retired team code shows that team's old department until its successor is
  recorded with the
  [org unit successors tool](../../../business-intelligence/write-tools/master/org_mapping/README.md).
  The pull does not point such rows out.
