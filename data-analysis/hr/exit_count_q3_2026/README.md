# Exit count for Q3 2026

Whether the 52 exits seen on the HR attrition dashboard or the 26 on Finance's leaver list is right
for July to September 2026, and why they differ. Read the [findings](findings.md). They hold totals
only. Made for request #13, for the finance controller and the HR lead.

From the repository root, after a pipeline run:

```sh
uv run python data-analysis/hr/exit_count_q3_2026/exit_count_analysis.py
```

It prints the counts behind the findings and writes them to `data/analysis/exit_count_q3_2026/`.
`exit_count_rules.py` holds the ways of counting; `exit_count_analysis.py` reads and writes. It
reads HR's exit and employee records as delivered, to see whether a difference is already there,
and the published tables for everything after that.

## Definitions

- **Q3 2026**: 1 July to 30 September 2026.
- **Exit on the dashboard**: an employment record whose last day employed falls in the period,
  voluntary or involuntary.
- **Exit on Finance's list**: anyone whose last paid day falls in the quarter, as the requester
  describes it. The list itself was not available.
