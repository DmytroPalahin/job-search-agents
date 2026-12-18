"""The decision records of docs/adr/ and their index.

A record has a number, which its file name and its title share, a status, a date and
three parts. The index lists every record under its title: a record that is not in the
table is a decision nobody finds.
"""

from pathlib import Path
import re

import pytest

from tools import ROOT

FOLDER: Path = ROOT / "docs" / "adr"
INDEX: Path = FOLDER / "README.md"
RECORDS: list[Path] = sorted(
    record for record in FOLDER.glob(pattern="*.md") if record != INDEX
)
NAME: re.Pattern[str] = re.compile(
    pattern=r"(?P<number>\d{4})-[a-z0-9]+(?:-[a-z0-9]+)*\.md"
)
TITLE: re.Pattern[str] = re.compile(pattern=r"# ADR-(?P<number>\d{4}): (?P<title>\S.*)")
STATUS: re.Pattern[str] = re.compile(
    pattern=r"\*\*Status:\*\* (?P<status>Proposed|Accepted|Deprecated|Superseded by "
    r"\[ADR-\d{4}\]\(\d{4}-[a-z0-9-]+\.md\)) · \*\*Date:\*\* \d{4}-\d{2}-\d{2}"
)
# a line of the table of the index: the link to a record, its title, its status
ROW: re.Pattern[str] = re.compile(
    pattern=r"^\| \[ADR-(?P<number>\d{4})\]\((?P<file>[^)]+)\) \| (?P<title>.+?) \| (?P<status>.+?) \|$",
    flags=re.MULTILINE,
)


def title_of(record: Path) -> re.Match[str]:
    """The first line of a record: its number and its title."""
    first: str = record.read_text(encoding="utf-8").splitlines()[0]
    found: re.Match[str] | None = TITLE.fullmatch(string=first)
    assert found, f"{record.name} does not start with `# ADR-NNNN: <title>`"
    return found


def status_of(record: Path) -> str:
    """The status of a record, as its third line gives it."""
    line: str = record.read_text(encoding="utf-8").splitlines()[2]
    found: re.Match[str] | None = STATUS.fullmatch(string=line)
    assert found, f"{record.name}: `{line}` is not a status and a date"
    return found["status"]


def test_the_records_are_found() -> None:
    assert RECORDS, "docs/adr/ holds no record"
    assert INDEX.exists()


def test_the_records_are_numbered_from_one_without_a_gap() -> None:
    names: list[re.Match[str] | None] = [
        NAME.fullmatch(string=record.name) for record in RECORDS
    ]
    assert all(names), "a record is not named NNNN-a-few-words.md"
    numbers: list[int] = [int(name["number"]) for name in names if name]
    assert numbers == list(range(1, len(RECORDS) + 1))


@pytest.mark.parametrize(
    argnames="record", argvalues=RECORDS, ids=lambda record: record.name
)
def test_a_record_carries_the_number_of_its_file(record: Path) -> None:
    assert title_of(record=record)["number"] == record.name[:4]


@pytest.mark.parametrize(
    argnames="record", argvalues=RECORDS, ids=lambda record: record.name
)
def test_a_record_has_a_status_a_date_and_its_three_parts(record: Path) -> None:
    assert status_of(record=record)
    parts: list[str] = re.findall(
        pattern=r"^## (.+)$",
        string=record.read_text(encoding="utf-8"),
        flags=re.MULTILINE,
    )
    assert parts == ["Context", "Decision", "Consequences"]


def test_the_index_lists_every_record_under_its_title_and_status() -> None:
    listed: list[tuple[str, str, str, str]] = [
        (row["number"], row["file"], row["title"], row["status"])
        for row in ROW.finditer(string=INDEX.read_text(encoding="utf-8"))
    ]
    written: list[tuple[str, str, str, str]] = [
        (
            title_of(record=record)["number"],
            record.name,
            title_of(record=record)["title"],
            status_of(record=record),
        )
        for record in RECORDS
    ]
    assert listed == written
