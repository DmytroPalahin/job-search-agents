"""Test doubles and invented data: what the tests give a port in place of the world.

They live with the tests and not in the package (ADR-0012): nobody who installs
`hustleops` needs a source that answers from a script. Every company, posting and
address here is invented.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

import httpx2

from hustleops.adapters.http_client import HttpClient
from hustleops.adapters.sources import CONNECTORS
from hustleops.domain.errors import SourceError, UnknownCompanyError
from hustleops.domain.posting import Posting
from hustleops.domain.watchlist import Company
from hustleops.settings import read_watchlist
from tools import ROOT

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from hustleops.adapters.sources.connector import Connector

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


class Clock:
    """The time, as a test tells it: it stands still, and moves on when the code under
    test sleeps or when the test moves it. No test waits for real.
    """

    START: datetime = datetime(2026, 12, 18, 8, 0, tzinfo=UTC)

    def __init__(self) -> None:
        # seconds since a moment that does not matter, as `time.monotonic` counts
        self.time: float = 1000.0
        # every wait the code under test asked for, in order
        self.waits: list[float] = []

    def __call__(self) -> float:
        return self.time

    def sleep(self, seconds: float) -> None:
        self.waits.append(seconds)
        self.time += seconds

    def now(self) -> datetime:
        """The date and the hour, which move with the seconds."""
        return self.START + timedelta(seconds=self.time - 1000.0)


class Reply(NamedTuple):
    """What a pretended source answers to one request."""

    status: int = 200
    headers: Mapping[str, str] = {}
    body: bytes = b"{}"


class Script:
    """A source that answers from a script, at the level of HTTP: what a test gives
    the client in place of the network.

    It is given the replies to make, in order, and makes the last one again for every
    further request. An error in place of a reply is raised, as a network that fails
    would raise it.
    """

    def __init__(self, *replies: Reply | Exception) -> None:
        self.replies: tuple[Reply | Exception, ...] = replies
        # the requests it received, in order: what a test reads to know what the
        # client really sent
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        turn: Reply | Exception = self.replies[
            min(len(self.requests), len(self.replies)) - 1
        ]
        if isinstance(turn, Exception):
            raise turn
        return httpx2.Response(
            status_code=turn.status, headers=turn.headers, content=turn.body
        )


def a_client(*replies: Reply | Exception) -> tuple[HttpClient, Script, Clock]:
    """The client of the connectors, on a source that makes these replies, with the
    script that received its requests and the clock that counted its waits.
    """
    script: Script = Script(*replies)
    clock: Clock = Clock()
    client: HttpClient = HttpClient(
        transport=httpx2.MockTransport(handler=script),
        clock=clock,
        sleep=clock.sleep,
        now=clock.now,
    )
    return client, script, clock


# the invented answers of the sources, one file per answer (ADR-0018)
ANSWERS: Path = Path(__file__).parent / "answers"


def recorded(*, connector: str, case: str) -> bytes:
    """The body of an invented answer of a source: `tests/answers/<connector>/<case>`,
    whatever its extension.
    """
    found: list[Path] = sorted((ANSWERS / connector).glob(pattern=f"{case}.*"))
    assert len(found) == 1, f"{connector}/{case}: {len(found)} files"
    return found[0].read_bytes()


def example_company(*, connector: str) -> Company:
    """The company the example watchlist reads through a connector: the tests ask the
    sources with the settings a person is shown, so the example cannot drift from what
    the connectors read.
    """
    companies: tuple[Company, ...] = read_watchlist(
        path=ROOT / "conf" / "example" / "watchlist.toml"
    ).companies
    found: list[Company] = [
        company for company in companies if company.connector == connector
    ]
    assert len(found) == 1, f"{connector}: {len(found)} companies in the example"
    return found[0]


def a_connector(
    name: str, *replies: Reply | Exception
) -> tuple[Connector, Script, Clock]:
    """A connector of the registry, on a source that makes these replies, with the
    script that received its requests and the clock that counted its waits.
    """
    client, script, clock = a_client(*replies)
    return CONNECTORS[name](client=client), script, clock
