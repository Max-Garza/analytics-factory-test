# Rehires pull

Everyone who has worked here more than once, one line per person: their name and, for each period,
the employee ID, hire date and last day, or `still employed`. Possible matches go in a second file.
It was made for request #17, for the rehire policy review, and is only for HR operations.

Run the pipeline first, then from the repository root:

```sh
uv run python data-pulls/hr/rehires/rehires_pull.py
```

It writes two CSV files to `data/pulls/`, which git ignores. Both hold names, so nobody outside HR
operations may receive them.

| File | Holds |
|---|---|
| `rehires_<date>.csv` | The list. Its number of people is the count. |
| `rehires_to_check_<date>.csv` | Records for HR operations to compare with the rehire paperwork before using the count. |

Each file starts with notes for the reader, then an empty line, then the table.

- Someone is on the list if `fct_rehire_period` links at least two of their employment records: the
  same name and home email, with each hire after the last day of the period before. Any gap counts,
  however short, and so do people who no longer work here.
- A rehire gets a new employee ID, so each period has its own.
- The name is the one on the latest record.
- A transfer between departments is a job change on the same record, so it is not a new period. The
  code owner said so on #17.
- The data is the snapshot of 2026-11-30, which the code owner said to use. The pull refuses data
  with later dates, because its files would carry the wrong date.

## Records to check

One line per employment record, ordered by name, so records that may be one person are together:

- every record that shares only a name or only a home email with another, or whose periods overlap
- every record on the list that shares its name with one of those, or with another person on the
  list. `on_the_list` is `yes` for these, and they are in the count.

A name that appears only once shares a home email with a record under another name. The files hold
no email addresses, so HR operations must look up which one.

## Before using it

- Early rehires may be missing: employments that ended before 2022 are not in the HR system.
- Contractors and interns cannot be told apart, so any in the HR system are included.
- Someone whose name and home email both changed is in neither file.
- The requester expected about 60 people. That is a guess, so it does not confirm the count.
