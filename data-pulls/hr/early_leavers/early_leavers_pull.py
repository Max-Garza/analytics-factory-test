"""List everyone hired in 2025 who left within 90 days of their first day at work.

Usage: ``uv run python data-pulls/hr/early_leavers/early_leavers_pull.py``
"""

import sys
from collections.abc import Sequence
from pathlib import Path

import duckdb
from analytics_data.published import MissingDataError, connect, published_dir
from early_leavers_rules import HIRE_YEAR, MAX_DAYS, hire_window, output_file

QUERY = Path(__file__).with_name("early_leavers.sql")


def early_leavers(connection: duckdb.DuckDBPyConnection) -> duckdb.DuckDBPyConnection:
    """Run the pull's query over the published marts."""
    hired_from, hired_to = hire_window()
    connection.execute(f"set variable hired_from = date '{hired_from.isoformat()}'")
    connection.execute(f"set variable hired_to = date '{hired_to.isoformat()}'")
    connection.execute(f"set variable max_days = {MAX_DAYS}")
    return connection.execute(QUERY.read_text(encoding="utf-8"))


def run(published: Path) -> tuple[Path, int]:
    """Write the list.

    Args:
        published: Folder of published marts.

    Returns:
        The file written and its number of rows.

    Raises:
        MissingDataError: If nothing has been published.
    """
    with connect(published) as connection:
        result = early_leavers(connection)
        columns = [column[0] for column in result.description]
        rows = result.fetchdf()[columns]
    target = output_file(published)
    target.parent.mkdir(parents=True, exist_ok=True)
    rows.to_csv(target, index=False, lineterminator="\n", date_format="%Y-%m-%d")
    return target, len(rows)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the pull and say where it went. It takes no arguments."""
    if argv is None:
        argv = sys.argv[1:]
    if argv:
        print("Pull failed: it takes no arguments", file=sys.stderr)
        return 2
    try:
        target, count = run(published_dir())
    except MissingDataError as error:
        print(f"Pull failed: {error}", file=sys.stderr)
        return 1
    print(f"{count} hired in {HIRE_YEAR} left within {MAX_DAYS} days: {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
