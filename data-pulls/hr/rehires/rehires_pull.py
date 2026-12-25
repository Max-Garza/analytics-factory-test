"""List everyone who has worked here more than once, and the records HR must check.

Usage: ``uv run python data-pulls/hr/rehires/rehires_pull.py``
"""

import csv
import sys
from collections.abc import Sequence
from pathlib import Path

import duckdb
from analytics_data.published import MissingDataError, connect, published_dir
from rehires_rules import (
    SNAPSHOT,
    Period,
    Table,
    check_notes,
    check_table,
    is_within_snapshot,
    list_notes,
    output_files,
    rehire_table,
)

QUERY = Path(__file__).with_name("rehires.sql")


class NewerDataError(ValueError):
    """Raised when the data is newer than the snapshot whose date the files would carry."""


def read_periods(connection: duckdb.DuckDBPyConnection) -> list[Period]:
    """Run the pull's query over the published marts.

    Raises:
        MissingDataError: If the data was published before the mart existed.
    """
    try:
        rows = connection.execute(QUERY.read_text(encoding="utf-8")).fetchall()
    except duckdb.CatalogException as error:
        raise MissingDataError(
            "fct_rehire_period is not published; run the pipeline first"
        ) from error
    return [Period(*row) for row in rows]


def write(target: Path, notes: Sequence[str], table: Table) -> None:
    """Write the notes, an empty line and the table, marked as UTF-8 so Excel shows names right."""
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerows([note] for note in notes)
        writer.writerow([])
        writer.writerow(table.columns)
        writer.writerows(table.rows)


def run(published: Path) -> tuple[tuple[Path, int], tuple[Path, int]]:
    """Write both files.

    Args:
        published: Folder of published marts.

    Returns:
        The list and its number of people, then the records to check and how many there are.

    Raises:
        MissingDataError: If the data it needs has not been published.
        NewerDataError: If the data is newer than the snapshot.
    """
    with connect(published) as connection:
        periods = read_periods(connection)
    if not is_within_snapshot(periods):
        raise NewerDataError(f"the data has dates after {SNAPSHOT}, the date the files would give")
    people, checks = rehire_table(periods), check_table(periods)
    list_file, check_file = output_files(published)
    write(list_file, list_notes(len(people.rows)), people)
    write(check_file, check_notes(len(checks.rows)), checks)
    return (list_file, len(people.rows)), (check_file, len(checks.rows))


def main(argv: Sequence[str] | None = None) -> int:
    """Run the pull and say where it went. It takes no arguments."""
    if argv is None:
        argv = sys.argv[1:]
    if argv:
        print("Pull failed: it takes no arguments", file=sys.stderr)
        return 2
    try:
        (list_file, people), (check_file, records) = run(published_dir())
    except (MissingDataError, NewerDataError) as error:
        print(f"Pull failed: {error}", file=sys.stderr)
        return 1
    print(f"{people} people worked here more than once, as of {SNAPSHOT}: {list_file}")
    print(f"{records} employment records to check: {check_file}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
