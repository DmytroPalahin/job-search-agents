"""The port of a source, the errors a connector raises, and the fake the tests use.

A connector is written against a promise: a name, and the postings of a company. The
fake keeps it without a network, so that the code that calls a source can be tested
before the first real connector exists, and after it without asking anyone.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import ValidationError
import pytest

from hustleops.domain.errors import (
    SourceError,
    SourceRefusedError,
    SourceUnavailableError,
    UnexpectedAnswerError,
    UnknownCompanyError,
)
from hustleops.domain.watchlist import Company
from hustleops.ports.source import Source
from tests.fakes import ACME, FakeSource, a_posting

if TYPE_CHECKING:
    from collections.abc import Sequence

    from hustleops.domain.posting import Posting

ERRORS: list[type[SourceError]] = [
    SourceRefusedError,
    SourceUnavailableError,
    UnexpectedAnswerError,
    UnknownCompanyError,
]


def test_a_company_says_who_is_watched_through_what_with_which_settings() -> None:
    assert ACME.name == "Acme Robotics"
    assert ACME.connector == "fake"
    assert ACME.settings == {"board": "acmerobotics"}


def test_a_company_may_need_no_settings() -> None:
    assert Company(name="Globex Analytics", connector="fake").settings == {}


@pytest.mark.parametrize(
    argnames="fields",
    argvalues=[
        {"connector": "fake"},
        {"name": "Acme Robotics"},
        {"name": " ", "connector": "fake"},
        {"name": "Acme Robotics", "connector": ""},
        {"name": "Acme Robotics", "connector": "fake", "settings": {"board": 7}},
        {"name": "Acme Robotics", "connector": "fake", "board": "acmerobotics"},
    ],
    ids=[
        "no name",
        "no connector",
        "an empty name",
        "an empty connector",
        "a setting that is not text",
        "a setting written beside the settings",
    ],
)
def test_a_company_written_wrong_is_refused(fields: dict[str, object]) -> None:
    with pytest.raises(expected_exception=ValidationError):
        Company.model_validate(obj=fields)


def test_a_company_cannot_be_changed() -> None:
    for name in ("name", "connector", "settings"):
        with pytest.raises(expected_exception=ValidationError, match="frozen"):
            setattr(ACME, name, "another")
    assert ACME.connector == "fake"


def test_the_fake_source_implements_the_port() -> None:
    """ty reads the first line, Python the second: both must hold."""
    source: Source = FakeSource()
    assert isinstance(source, Source)
    assert source.name == "fake"


def test_an_object_without_the_question_is_not_a_source() -> None:
    class Named:
        name: str = "named"

    assert not isinstance(Named(), Source)


def test_a_source_returns_the_postings_of_a_company() -> None:
    first: Posting = a_posting()
    second: Posting = a_posting(source_id="4013", title="Site Reliability Engineer")
    source: Source = FakeSource(answers={"Acme Robotics": [first, second]})
    found: Sequence[Posting] = source.postings(company=ACME)
    assert list(found) == [first, second]


def test_a_company_with_no_posting_is_not_an_error() -> None:
    source: Source = FakeSource(answers={"Acme Robotics": []})
    assert list(source.postings(company=ACME)) == []


def test_the_fake_source_remembers_who_it_was_asked_for() -> None:
    globex: Company = Company(name="Globex Analytics", connector="fake")
    source: FakeSource = FakeSource(
        answers={"Acme Robotics": [], "Globex Analytics": []}
    )
    source.postings(company=globex)
    source.postings(company=ACME)
    assert source.asked == [globex, ACME]


def test_a_company_the_source_does_not_know_is_an_error_with_a_name() -> None:
    source: Source = FakeSource()
    with pytest.raises(expected_exception=UnknownCompanyError) as unknown:
        source.postings(company=ACME)
    assert (unknown.value.source, unknown.value.company) == ("fake", "Acme Robotics")


@pytest.mark.parametrize(
    argnames="kind", argvalues=ERRORS, ids=lambda kind: kind.__name__
)
def test_a_source_raises_the_error_it_met(kind: type[SourceError]) -> None:
    error: SourceError = kind(source="fake", company="Acme Robotics", reason="a reason")
    source: Source = FakeSource(answers={"Acme Robotics": error})
    with pytest.raises(expected_exception=kind) as raised:
        source.postings(company=ACME)
    assert raised.value is error


@pytest.mark.parametrize(
    argnames="kind", argvalues=ERRORS, ids=lambda kind: kind.__name__
)
def test_an_error_of_a_source_says_which_source_which_company_and_why(
    kind: type[SourceError],
) -> None:
    error: SourceError = kind(
        source="greenhouse", company="Acme Robotics", reason="the answer was 403"
    )
    assert isinstance(error, SourceError)
    assert (error.source, error.company) == ("greenhouse", "Acme Robotics")
    assert error.reason == "the answer was 403"
    assert str(error) == "greenhouse, Acme Robotics: the answer was 403"


def test_the_errors_of_a_source_are_told_apart_by_their_class() -> None:
    """What is done next depends on the reason: one class must not hide another."""
    for kind in ERRORS:
        others: list[type[SourceError]] = [other for other in ERRORS if other != kind]
        assert not issubclass(kind, tuple(others))
