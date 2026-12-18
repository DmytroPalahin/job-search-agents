"""Test doubles and invented data: what the tests give a port in place of the world.

They live with the tests and not in the package (ADR-0012): nobody who installs
`hustleops` needs a source that answers from a script. Every company, posting and
address here is invented.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from hustleops.domain.errors import SourceError, UnknownCompanyError
from hustleops.domain.posting import Posting
from hustleops.domain.watchlist import Company

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

ACME: Company = Company(
    name="Acme Robotics", connector="fake", settings={"board": "acmerobotics"}
)


def posting_fields(**changes: Any) -> dict[str, Any]:
    """The fields of an invented posting, with those a test wants otherwise.

    A test that needs a posting the package must refuse gives these to
    `Posting.model_validate`: a wrong field is then a matter for pydantic, not for the
    type checker.
    """
    fields: dict[str, Any] = {
        "source": "fake",
        "source_id": "4012",
        "company": "Acme Robotics",
        "title": "Backend Engineer, Fleet Telemetry",
        "place": "Lyon, France",
        "url": "https://jobs.example.com/acmerobotics/4012",
        "text": "<p>Robots report what they do. You build what listens.</p>",
        "published_at": datetime(2026, 12, 1, 9, 30, tzinfo=UTC),
        "updated_at": datetime(2026, 12, 10, 14, 0, tzinfo=UTC),
        "raw": {"id": 4012, "title": "Backend Engineer, Fleet Telemetry"},
    }
    return fields | changes


def a_posting(**changes: Any) -> Posting:
    """An invented posting, with the fields a test wants otherwise."""
    return Posting.model_validate(obj=posting_fields(**changes))


class FakeSource:
    """A source that answers from a script.

    It is given, for the name of a company, the postings to return or the error to
    raise. A company it was given nothing for is unknown to it, as it would be at a
    real source.
    """

    name: str = "fake"

    def __init__(
        self, *, answers: Mapping[str, Sequence[Posting] | SourceError] | None = None
    ) -> None:
        self.answers: dict[str, Sequence[Posting] | SourceError] = dict(answers or {})
        # the companies it was asked for, in order: what a test reads to know what
        # the code under test did with the port
        self.asked: list[Company] = []

    def postings(self, *, company: Company) -> Sequence[Posting]:
        self.asked.append(company)
        answer: Sequence[Posting] | SourceError | None = self.answers.get(company.name)
        if answer is None:
            raise UnknownCompanyError(
                source=self.name,
                company=company.name,
                reason="the script has no answer for this company",
            )
        if isinstance(answer, SourceError):
            raise answer
        return answer
