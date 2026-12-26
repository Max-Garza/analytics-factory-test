"""List everyone hired in a year who left within 90 days of their first day at work.

Usage: ``uv run python data-pulls/hr/early_leavers/early_leavers_pull.py [--year 2024]``
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

import duckdb
from analytics_data.published import MissingDataError, connect, published_dir
from early_leavers_rules import DEFAULT_YEAR, HIRE_YEARS, MAX_DAYS, hire_window, output_file

QUERY = Path(__file__).with_name("early_leavers.sql")


def early_leavers(connection: duckdb.DuckDBPyConnection, year: int) -> duckdb.DuckDBPyConnection:
    """Run the pull's query over the published marts, for people hired in the year."""
    hired_from, hired_to = hire_window(year)
    connection.execute(f"set variable hired_from = date '{hired_from.isoformat()}'")
    connection.execute(f"set variable hired_to = date '{hired_to.isoformat()}'")
    connection.execute(f"set variable max_days = {MAX_DAYS}")
    return connection.execute(QUERY.read_text(encoding="utf-8"))


def run(published: Path, year: int) -> tuple[Path, int]:
    """Write the list of one hire year.

    Args:
        published: Folder of published marts.
        year: Year of the first day at work.

    Returns:
        The file written and its number of rows.

    Raises:
        MissingDataError: If nothing has been published.
    """
    with connect(published) as connection:
        result = early_leavers(connection, year)
        columns = [column[0] for column in result.description]
        rows = result.fetchdf()[columns]
    target = output_file(published, year)
    target.parent.mkdir(parents=True, exist_ok=True)
    rows.to_csv(target, index=False, lineterminator="\n", date_format="%Y-%m-%d")
    return target, len(rows)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the pull for one hire year and say where it went."""
    parser = argparse.ArgumentParser(description="List people who left within 90 days of joining.")
    parser.add_argument(
        "--year",
        type=int,
        choices=HIRE_YEARS,
        default=DEFAULT_YEAR,
        help="year of the first day at work (default: %(default)s)",
    )
    year = parser.parse_args(argv).year
    try:
        target, count = run(published_dir(), year)
    except MissingDataError as error:
        print(f"Pull failed: {error}", file=sys.stderr)
        return 1
    print(f"{count} hired in {year} left within {MAX_DAYS} days: {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
