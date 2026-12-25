"""Who goes on the list of rehires, which records HR must check, and what the files say."""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import date
from pathlib import Path
from typing import NamedTuple

# The code owner said to use this snapshot and to give its date on the list.
SNAPSHOT = date(2026, 11, 30)
STILL_EMPLOYED = "still employed"
CHECK_COLUMNS = (
    "first_name",
    "last_name",
    "employee_id",
    "hire_date",
    "last_day",
    "on_the_list",
)


class Period(NamedTuple):
    """One employment record, in the order the query selects its columns."""

    employee_id: str
    first_name: str
    last_name: str
    hire_date: date
    last_day: date | None
    person_key: str
    is_confirmed: bool


class Table(NamedTuple):
    """Column names, and rows of text to write under them."""

    columns: tuple[str, ...]
    rows: list[tuple[str, ...]]


def is_within_snapshot(periods: Iterable[Period], snapshot: date = SNAPSHOT) -> bool:
    """Say whether no period starts or ends after the snapshot, as in newer data some would."""
    return all(
        period.hire_date <= snapshot and (period.last_day is None or period.last_day <= snapshot)
        for period in periods
    )


def rehire_table(periods: Iterable[Period]) -> Table:
    """Build the list: one row per person, with all of their periods, oldest first.

    Args:
        periods: Employment records. Those that are not confirmed are left out.

    Returns:
        People ordered by name, with as many period columns as the person with most needs.
    """
    by_person: dict[str, list[Period]] = defaultdict(list)
    for period in periods:
        if period.is_confirmed:
            by_person[period.person_key].append(period)
    people = [sorted(person, key=_by_start) for person in by_person.values()]
    people.sort(key=lambda person: (_name_key(person[-1]), person[0].employee_id))
    most = max((len(person) for person in people), default=0)
    columns = ["first_name", "last_name"]
    for number in range(1, most + 1):
        columns += [f"employee_id_{number}", f"hire_date_{number}", f"last_day_{number}"]
    rows = []
    for person in people:
        cells = [*_name(person[-1])]
        for period in person:
            cells += _dates(period)
        rows.append((*cells, *[""] * (len(columns) - len(cells))))
    return Table(tuple(columns), rows)


def check_table(periods: Sequence[Period]) -> Table:
    """Build the records to check: the doubtful ones, and those on the list that they may match.

    Two confirmed people with the same name may be one person too, so their records are included.

    Args:
        periods: Employment records, confirmed or not.

    Returns:
        One row per record, ordered by name and then by hire date.
    """
    people_by_name: dict[tuple[str, str], set[str]] = defaultdict(set)
    for period in periods:
        people_by_name[_name_key(period)].add(period.person_key)
    doubtful = [
        period
        for period in periods
        if not period.is_confirmed or len(people_by_name[_name_key(period)]) > 1
    ]
    doubtful.sort(key=lambda period: (_name_key(period), _by_start(period)))
    return Table(
        CHECK_COLUMNS,
        [
            (*_name(period), *_dates(period), "yes" if period.is_confirmed else "no")
            for period in doubtful
        ],
    )


def list_notes(people: int, snapshot: date = SNAPSHOT) -> tuple[str, ...]:
    """Say what the reader of the list must know before using it."""
    return (
        f"People who have worked here more than once: {people}. "
        f"From the HR data of {snapshot.isoformat()}.",
        "Early rehires may be missing: the HR system has no employments that ended before 2022.",
        "Contractors and interns cannot be told apart in the HR data, so any there are included.",
        "Possible matches are not counted. Check them in the other file before using the count.",
        "For HR operations only.",
    )


def check_notes(records: int, snapshot: date = SNAPSHOT) -> tuple[str, ...]:
    """Say what the reader of the records to check must do with them."""
    return (
        f"Employment records to check: {records}. From the HR data of {snapshot.isoformat()}.",
        "Records with the same name may or may not be one person. Compare them with the paperwork.",
        "A name that appears once shares a home email with a record under another name.",
        "Records marked yes under on_the_list are already in the count. The others are not.",
        "For HR operations only.",
    )


def output_files(published: Path, snapshot: date = SNAPSHOT) -> tuple[Path, Path]:
    """Return where the list and the records to check go: beside the published data."""
    folder = published.parent / "pulls"
    day = snapshot.isoformat()
    return folder / f"rehires_{day}.csv", folder / f"rehires_to_check_{day}.csv"


def _by_start(period: Period) -> tuple[date, str]:
    return period.hire_date, period.employee_id


def _name(period: Period) -> tuple[str, str]:
    return period.first_name.strip(), period.last_name.strip()


def _name_key(period: Period) -> tuple[str, str]:
    first, last = _name(period)
    return last.lower(), first.lower()


def _dates(period: Period) -> tuple[str, str, str]:
    last_day = period.last_day.isoformat() if period.last_day else STILL_EMPLOYED
    return period.employee_id, period.hire_date.isoformat(), last_day
