"""A posting as collected: what it keeps, what it refuses, and when it has changed.

The steps that call a model run on new and changed postings only, so the content hash
decides what costs money: it must move with what a person reads, and with nothing
else.
"""

from datetime import UTC, datetime
from hashlib import sha256
from typing import Any

from pydantic import ValidationError
import pytest

from hustleops.domain.posting import CONTENT, Posting
from tests.fakes import a_posting, posting_fields


def refusal(**changes: Any) -> str:
    """Why a posting with these fields is refused: the fields at fault, the reasons."""
    with pytest.raises(expected_exception=ValidationError) as refused:
        Posting.model_validate(obj=posting_fields(**changes))
    return str(refused.value)


def test_a_posting_keeps_what_the_source_gave() -> None:
    posting: Posting = a_posting()
    assert (posting.source, posting.source_id) == ("fake", "4012")
    assert posting.company == "Acme Robotics"
    assert posting.title == "Backend Engineer, Fleet Telemetry"
    assert posting.place == "Lyon, France"
    assert posting.url == "https://jobs.example.com/acmerobotics/4012"
    assert posting.text.startswith("<p>Robots report")
    assert posting.published_at == datetime(2026, 12, 1, 9, 30, tzinfo=UTC)
    assert posting.updated_at == datetime(2026, 12, 10, 14, 0, tzinfo=UTC)
    assert posting.raw == {"id": 4012, "title": "Backend Engineer, Fleet Telemetry"}


def test_the_text_is_kept_as_it_was_written() -> None:
    """Its markup, its line breaks and its spaces are part of what the source gave."""
    written: str = "\n  <h2>About the job</h2>\n\n<p>Two lines.</p>  \n"
    assert a_posting(text=written).text == written


def test_the_spaces_around_a_name_are_dropped() -> None:
    posting: Posting = a_posting(title="  Data Engineer \n", place="\tLyon ")
    assert (posting.title, posting.place) == ("Data Engineer", "Lyon")


def test_a_source_may_give_no_place_and_no_date() -> None:
    fields: dict[str, Any] = posting_fields()
    for name in ("place", "published_at", "updated_at"):
        del fields[name]
    posting: Posting = Posting.model_validate(obj=fields)
    assert posting.place is None
    assert posting.published_at is None
    assert posting.updated_at is None


def test_a_posting_cannot_be_changed() -> None:
    posting: Posting = a_posting()
    for name in ("title", "updated_at", "raw"):
        with pytest.raises(expected_exception=ValidationError, match="frozen"):
            setattr(posting, name, None)
    assert posting == a_posting()


@pytest.mark.parametrize(
    argnames="name",
    argvalues=["source", "source_id", "company", "title", "url", "text", "raw"],
)
def test_a_posting_without_one_of_its_fields_is_refused(name: str) -> None:
    fields: dict[str, Any] = posting_fields()
    del fields[name]
    with pytest.raises(expected_exception=ValidationError) as refused:
        Posting.model_validate(obj=fields)
    assert [(error["loc"], error["type"]) for error in refused.value.errors()] == [
        ((name,), "missing")
    ]


@pytest.mark.parametrize(
    argnames="name", argvalues=["source", "source_id", "company", "title", "place"]
)
@pytest.mark.parametrize(argnames="empty", argvalues=["", "   ", "\n"])
def test_a_name_with_nothing_in_it_is_refused(name: str, empty: str) -> None:
    assert "at least 1 character" in refusal(**{name: empty})


@pytest.mark.parametrize(argnames="empty", argvalues=["", "  \n\t "])
def test_a_text_with_nothing_to_read_is_refused(empty: str) -> None:
    assert "text" in refusal(text=empty)


def test_a_number_is_not_turned_into_a_name() -> None:
    """An identifier is written as text by the connector, not guessed from a number."""
    assert "source_id" in refusal(source_id=4012)


def test_a_field_the_posting_does_not_know_is_refused() -> None:
    assert "Extra inputs are not permitted" in refusal(salary="60 000 EUR")


def test_a_date_without_a_time_zone_is_refused() -> None:
    """Which moment it names would depend on the machine that reads it."""
    aware: datetime = datetime(2026, 12, 1, 9, 30, tzinfo=UTC)
    naive: datetime = aware.replace(tzinfo=None)
    assert "timezone" in refusal(published_at=naive)
    assert "timezone" in refusal(updated_at=naive)


@pytest.mark.parametrize(
    argnames="address",
    argvalues=[
        "javascript:alert(1)",
        "file:///etc/passwd",
        "ftp://jobs.example.com/4012",
        "/acmerobotics/4012",
        "jobs.example.com/4012",
        "https://",
        "",
    ],
)
def test_an_address_that_does_not_lead_to_a_page_is_refused(address: str) -> None:
    """The address becomes a link in a message: only http and https are let through."""
    assert "an address starts with http:// or https://" in refusal(url=address)


def test_the_answer_as_it_came_is_json() -> None:
    """It is stored as JSON: what JSON cannot write is refused when it is collected."""
    assert "raw" in refusal(raw={"seen": {1, 2}})
    assert "raw" in refusal(raw=["not", "an", "object"])


def test_the_same_content_has_the_same_hash() -> None:
    assert a_posting().content_hash == a_posting().content_hash


@pytest.mark.parametrize(argnames="name", argvalues=CONTENT)
def test_the_hash_changes_with_each_field_a_person_reads(name: str) -> None:
    other: dict[str, str] = {
        "company": "Globex Analytics",
        "title": "Backend Engineer, Fleet Telemetry (Senior)",
        "place": "Remote - EU",
        "url": "https://jobs.example.com/acmerobotics/4012-backend-engineer",
        "text": "<p>Robots report what they do. You build what answers.</p>",
    }
    assert a_posting(**{name: other[name]}).content_hash != a_posting().content_hash


def test_the_hash_tells_no_place_from_an_empty_one() -> None:
    assert a_posting(place=None).content_hash != a_posting().content_hash


def test_the_hash_ignores_the_dates_the_identifier_and_the_answer_as_it_came() -> None:
    """They move while the posting says nothing else: a model must not read it again."""
    moved: Posting = a_posting(
        source="another",
        source_id="9000",
        published_at=None,
        updated_at=datetime(2027, 1, 5, 8, 0, tzinfo=UTC),
        raw={"id": 4012, "views": 318, "updated_at": "2027-01-05T08:00:00Z"},
    )
    assert moved.content_hash == a_posting().content_hash


def test_the_hash_of_a_posting_is_the_same_in_every_version_of_the_package() -> None:
    """A stored hash is compared with one computed later, by a later version.

    The hash is the SHA-256 of the lines below, written as they are: a change of the
    fields of CONTENT, of their order or of the way they are written makes every
    stored posting look changed once, and this test says so before a release does.
    """
    written: str = (
        '{"company":"Acme Robotics",'
        '"place":null,'
        '"text":"<p>Robots report what they do. You build what listens.</p>",'
        '"title":"Ingénieur·e données",'
        '"url":"https://jobs.example.com/acmerobotics/4012"}'
    )
    posting: Posting = a_posting(title="Ingénieur·e données", place=None)
    assert posting.content_hash == sha256(written.encode(encoding="utf-8")).hexdigest()
    assert posting.content_hash == (
        "d2add1cf7f7cf7e7ad69879b5d270e0e09652bff3fd9b256bd6a018d25cbc0fc"
    )
