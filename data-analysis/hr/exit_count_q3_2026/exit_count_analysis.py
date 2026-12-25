"""Write the exit counts for Q3 2026 behind the finding, as totals only.

Usage: ``uv run python data-analysis/hr/exit_count_q3_2026/exit_count_analysis.py``
"""

import sys
from pathlib import Path

import pandas as pd
from analytics_data.published import MissingDataError, published_dir, read_published
from exit_count_rules import QUARTER_END, QUARTER_START, checks, dashboard_months


def read_source(table: str, landing: Path) -> pd.DataFrame:
    """Read one HR table as delivered, before any modeling.

    Raises:
        MissingDataError: If the file has not been delivered.
    """
    path = landing / "hris" / f"{table}.parquet"
    if not path.is_file():
        raise MissingDataError(f"{path} does not exist; generate the data first")
    return pd.read_parquet(path)


def run(published: Path) -> dict[str, pd.DataFrame]:
    """Compute the tables and write them beside the published data, which git ignores.

    Returns:
        The tables by file name, without the ending.

    Raises:
        MissingDataError: If a table is missing. Nothing is written.
    """
    landing = published.parent / "landing"
    months = read_published("fct_employee_month", published)
    results = {
        "checks": checks(
            read_source("termination", landing),
            read_source("employee", landing),
            read_published("fct_termination", published),
            months,
        ),
        "months": dashboard_months(months, QUARTER_START, QUARTER_END),
    }
    folder = published.parent / "analysis" / "exit_count_q3_2026"
    folder.mkdir(parents=True, exist_ok=True)
    for name, table in results.items():
        table.to_csv(folder / f"{name}.csv", index=False, lineterminator="\n")
    return results


def main() -> int:
    """Run over the repository's published data and print the totals."""
    try:
        results = run(published_dir())
    except MissingDataError as error:
        print(f"Analysis failed: {error}", file=sys.stderr)
        return 1
    for table in results.values():
        print(table.to_string(index=False), end="\n\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
