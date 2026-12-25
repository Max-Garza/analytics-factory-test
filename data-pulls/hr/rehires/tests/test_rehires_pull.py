"""The pull's rules over made-up records, and the files it writes."""

import csv
from datetime import date
from pathlib import Path

import duckdb
import pytest
from rehires_pull import main, run
from rehires_rules import Period, check_table, is_within_snapshot, rehire_table

EARLY = (date(2020, 1, 1), date(2022, 3, 31))
MIDDLE = (date(2022, 4, 1), date(2023, 1, 31))
NOW = (date(2024, 1, 1), None)


def period(
    employee_id: str, name: str, dates: tuple[date, date | None], key: str | None = None
) -> Period:
    """One record, confirmed as part of the person with that key, or to check without one."""
    first, last = name.split("_")
    return Period(employee_id, first, last, *dates, key or employee_id, key is not None)


ADA = [
    period("E9", "Ada_Lee", NOW, "E1"),
    period("E1", "Ada_Lee", EARLY, "E1"),
    period("E5", "ADA_Lee ", MIDDLE, "E1"),
]
BO = [period("E2", "Bo_Kim", EARLY, "E2"), period("E3", "Bo_Kim", MIDDLE, "E2")]


def test_each_person_is_one_row_with_periods_in_order() -> None:
    """IDs do not follow time, a shorter history leaves cells empty, and people sort by name."""
    table = rehire_table([*ADA, *BO])

    assert table.columns == (
        *("first_name", "last_name"),
        *("employee_id_1", "hire_date_1", "last_day_1"),
        *("employee_id_2", "hire_date_2", "last_day_2"),
        *("employee_id_3", "hire_date_3", "last_day_3"),
    )
    assert table.rows == [
        (
            *("Bo", "Kim", "E2", "2020-01-01", "2022-03-31"),
            *("E3", "2022-04-01", "2023-01-31", "", "", ""),
        ),
        (
            *("Ada", "Lee", "E1", "2020-01-01", "2022-03-31"),
            *("E5", "2022-04-01", "2023-01-31", "E9", "2024-01-01", "still employed"),
        ),
    ]


def test_the_latest_name_is_shown() -> None:
    """Names on linked records can differ in capitals."""
    periods = [period("E1", "ada_lee", EARLY, "E1"), period("E2", "Ada_Lee", NOW, "E1")]

    assert rehire_table(periods).rows[0][:2] == ("Ada", "Lee")


def test_records_to_check_are_never_on_the_list() -> None:
    """Only the other file has them, and a person with no namesake is not in that file."""
    doubtful = [period("E6", "Cy_Roe", EARLY), period("E7", "Cy_Roe", NOW)]

    assert rehire_table(doubtful).rows == []
    assert check_table([*ADA, *doubtful]).rows == [
        ("Cy", "Roe", "E6", "2020-01-01", "2022-03-31", "no"),
        ("Cy", "Roe", "E7", "2024-01-01", "still employed", "no"),
    ]


def test_a_doubtful_record_comes_with_the_person_it_may_match() -> None:
    """Without them, HR would see one record with nothing to compare it to."""
    rows = check_table([*BO, period("E8", "BO_kim", NOW)]).rows

    assert [(row[2], row[-1]) for row in rows] == [("E2", "yes"), ("E3", "yes"), ("E8", "no")]


def test_two_people_on_the_list_with_one_name_are_to_check() -> None:
    """They stay two rows, and HR is shown that they may be one person."""
    namesake = [period("E6", "Bo_Kim", EARLY, "E6"), period("E7", "Bo_Kim", NOW, "E6")]

    assert len(rehire_table([*BO, *namesake]).rows) == 2
    assert {row[2] for row in check_table([*BO, *namesake]).rows} == {"E2", "E3", "E6", "E7"}


def test_snapshot_covers_dates_up_to_its_own_day() -> None:
    """A later hire or last day means that the data is newer."""
    day, later = date(2026, 11, 30), date(2026, 12, 1)

    assert is_within_snapshot([period("E1", "Ada_Lee", (day, None))])
    assert not is_within_snapshot([period("E1", "Ada_Lee", (later, None))])
    assert not is_within_snapshot([period("E1", "Ada_Lee", (day, later))])


def publish(folder: Path, rows: str) -> Path:
    """Write a mart with the given rows."""
    folder.mkdir(exist_ok=True)
    duckdb.sql(
        f"""select * from (values {rows}) as t (employee_id, first_name, last_name, hire_date,
            termination_date, person_key, match_status)"""
    ).write_parquet(str(folder / "fct_rehire_period.parquet"))
    return folder


def read(path: Path) -> list[list[str]]:
    """Every line of a written file."""
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.reader(file))


ZOE = """
    ('E1', 'Zoë', 'Lee', date '2020-01-01', date '2022-03-31', 'E1', 'confirmed'),
    ('E2', 'Zoë', 'Lee', date '2023-01-01', null::date, 'E1', 'confirmed'),
    ('E3', 'Cy', 'Roe', date '2020-01-01', date '2022-03-31', 'E3', 'to_check'),
    ('E4', 'Cy', 'Roe', date '2023-01-01', null, 'E4', 'to_check')"""


def test_files_carry_the_date_the_warnings_and_the_rows(tmp_path: Path) -> None:
    """The list says what the requester and the code owner asked it to say."""
    (list_file, people), (check_file, records) = run(publish(tmp_path / "published", ZOE))

    assert (people, records) == (1, 2)
    assert list_file.name == "rehires_2026-11-30.csv"
    assert check_file.name == "rehires_to_check_2026-11-30.csv"
    lines = read(list_file)
    notes = " ".join(line[0] for line in lines[: lines.index([])])
    for text in ("more than once: 1.", "2026-11-30", "Early rehires may be missing", "Contractors"):
        assert text in notes
    assert [line[:3] for line in lines[lines.index([]) + 1 :]] == [
        ["first_name", "last_name", "employee_id_1"],
        ["Zoë", "Lee", "E1"],
    ]
    checks = read(check_file)
    assert [line[2] for line in checks[checks.index([]) + 1 :]] == ["employee_id", "E3", "E4"]


def test_nobody_rehired_still_writes_both_files(tmp_path: Path) -> None:
    """An empty result says zero and has a header."""
    published = publish(
        tmp_path / "published",
        "('E1', 'A', 'B', date '2020-01-01', null::date, 'E1', 'to_check')",
    )
    duckdb.sql(
        f"select * from read_parquet('{(published / 'fct_rehire_period.parquet').as_posix()}')"
        " where false"
    ).write_parquet(str(published / "empty.parquet"))
    (published / "empty.parquet").replace(published / "fct_rehire_period.parquet")

    (list_file, people), (check_file, records) = run(published)

    assert (people, records) == (0, 0)
    assert read(list_file)[-1] == ["first_name", "last_name"]
    assert read(check_file)[-1][0] == "first_name"


@pytest.mark.parametrize(
    ("rows", "reason"),
    [
        (None, "nothing is published"),
        ("other", "fct_rehire_period is not published"),
        (
            "('E1', 'A', 'B', date '2026-12-01', null::date, 'E1', 'to_check')",
            "dates after 2026-11-30",
        ),
    ],
)
def test_data_it_cannot_use_fails_and_writes_nothing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    rows: str | None,
    reason: str,
) -> None:
    """Nothing published, published before the mart existed, or newer than the snapshot."""
    folder = tmp_path / "published"
    folder.mkdir()
    if rows == "other":
        duckdb.sql("select 1 as one").write_parquet(str(folder / "dim_date.parquet"))
    elif rows:
        publish(folder, rows)
    monkeypatch.setenv("ANALYTICS_PUBLISHED", str(folder))

    assert main([]) == 1

    assert reason in capsys.readouterr().err
    assert not (tmp_path / "pulls").exists()


def test_arguments_are_refused(capsys: pytest.CaptureFixture[str]) -> None:
    """There is nothing to choose."""
    assert main(["--date", "2026-01-01"]) == 2
    assert "no arguments" in capsys.readouterr().err
