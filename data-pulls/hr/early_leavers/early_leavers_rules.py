"""Who counts as hired in the year and as leaving early, and where the list is written."""

from datetime import date
from pathlib import Path

# The hire years a request has settled the rules for, and the one listed unless asked otherwise.
HIRE_YEARS = (2024, 2025)
DEFAULT_YEAR = 2025
# A last day exactly this many days after the first day still counts.
MAX_DAYS = 90


def hire_window(year: int) -> tuple[date, date]:
    """Return the earliest and latest first day at work that count, both included."""
    return date(year, 1, 1), date(year, 12, 31)


def output_file(published: Path, year: int) -> Path:
    """Return where a year's list goes: beside the published data, which git ignores."""
    return published.parent / "pulls" / f"early_leavers_{year}.csv"
