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
from hustleops.domain.errors import SourceError, StoreError, UnknownCompanyError
from hustleops.domain.history import (
    Figures,
    Kept,
    Streak,
    Version,
    aware,
    refuse_what_cannot_be_kept,
)
from hustleops.domain.posting import Posting
from hustleops.domain.watchlist import Company
from hustleops.settings import read_watchlist
from tools import ROOT

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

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


class Routes:
    """A source that answers by address, at the level of HTTP: what a test gives the
    client when the code under test asks more than one address, the rules of a site
    and then its postings, a list and then each of its items.

    It is given a reply for each address, written whole, and makes it as often as
    the address is asked. An address it was given nothing for gets the reply of
    `otherwise`, and fails the test when there is none: the code under test asked
    what it should not have.
    """

    def __init__(
        self,
        replies: Mapping[str, Reply | Exception],
        *,
        otherwise: Reply | Exception | None = None,
    ) -> None:
        self.replies: dict[str, Reply | Exception] = dict(replies)
        self.otherwise: Reply | Exception | None = otherwise
        # the requests it received, in order
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        turn: Reply | Exception | None = self.replies.get(
            str(request.url), self.otherwise
        )
        assert turn is not None, f"the test gave no reply for {request.url}"
        if isinstance(turn, Exception):
            raise turn
        return httpx2.Response(
            status_code=turn.status, headers=turn.headers, content=turn.body
        )

    @property
    def asked(self) -> list[str]:
        """The addresses that were asked, in order."""
        return [str(request.url) for request in self.requests]


def a_client_on(
    source: Callable[[httpx2.Request], httpx2.Response],
) -> tuple[HttpClient, Clock]:
    """The client of the connectors, on a source a test wrote, with the clock that
    counted its waits.
    """
    clock: Clock = Clock()
    client: HttpClient = HttpClient(
        transport=httpx2.MockTransport(handler=source),
        clock=clock,
        sleep=clock.sleep,
        now=clock.now,
    )
    return client, clock


def a_client(*replies: Reply | Exception) -> tuple[HttpClient, Script, Clock]:
    """The client of the connectors, on a source that makes these replies, with the
    script that received its requests and the clock that counted its waits.
    """
    script: Script = Script(*replies)
    client, clock = a_client_on(script)
    return client, script, clock


class Hosts:
    """Several sources at once, at the level of HTTP: each host answers from a script
    of its own, so that a run can read several companies and fail on one of them.

    A host is given one reply, which it makes to every request, or the `Routes` of a
    source that is asked more than one address. A host that was given nothing is one
    the code under test should not have asked: the test fails on it.
    """

    def __init__(self, replies: Mapping[str, Reply | Exception | Routes]) -> None:
        self.scripts: dict[str, Script | Routes] = {
            host: reply if isinstance(reply, Routes) else Script(reply)
            for host, reply in replies.items()
        }
        self.clock: Clock = Clock()
        # how many clients were made on these hosts
        self.clients: int = 0

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        return self.scripts[request.url.host](request)

    def answer(self, *, host: str, reply: Reply | Exception) -> None:
        """Give a host another reply to make from now on, to whatever it is asked."""
        self.scripts[host] = Script(reply)

    def client(self) -> HttpClient:
        """A client of the connectors on these hosts, whose waits are counted and
        not waited.
        """
        self.clients += 1
        return HttpClient(
            transport=httpx2.MockTransport(handler=self),
            clock=self.clock,
            sleep=self.clock.sleep,
            now=self.clock.now,
        )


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


# a company in the store: its name, its connector and its settings
type Watched = tuple[str, str, tuple[tuple[str, str], ...]]


class KeptRun:
    """A run, as the store in memory keeps it."""

    def __init__(self, *, started_at: datetime) -> None:
        self.started_at: datetime = started_at
        self.finished_at: datetime | None = None
        # for each company the run read: the figures of its answer, or the error
        # that stood in its place
        self.outcomes: dict[Watched, Figures | SourceError | StoreError] = {}
        # the moment each of them was kept
        self.at: dict[Watched, datetime] = {}


class MemoryStore:
    """A store that keeps everything in memory, by the rules of the port.

    The tests of the port run on it and on PostgreSQL alike (`tests/test_store.py`):
    what holds for one holds for the other. A test that needs a store and no
    database takes this one.
    """

    def __init__(self) -> None:
        # the runs by their number, and what is kept for each company
        self.runs: dict[int, KeptRun] = {}
        self.postings: dict[Watched, dict[str, Kept]] = {}

    @staticmethod
    def watched(*, company: Company) -> Watched:
        return (
            company.name,
            company.connector,
            tuple(sorted(company.settings.items())),
        )

    def run(self, *, number: int) -> KeptRun:
        if number not in self.runs:
            raise StoreError(reason=f"there is no run {number}")
        return self.runs[number]

    def start_run(self, *, at: datetime) -> int:
        aware(at=at)
        number: int = len(self.runs) + 1
        self.runs[number] = KeptRun(started_at=at)
        return number

    def finish_run(self, *, run: int, at: datetime) -> None:
        aware(at=at)
        self.run(number=run).finished_at = at

    def outcome(
        self,
        *,
        run: int,
        company: Company,
        outcome: Figures | SourceError | StoreError,
        at: datetime,
    ) -> None:
        """Keep what a run did with a company: once, as a table would."""
        kept: KeptRun = self.run(number=run)
        watched: Watched = self.watched(company=company)
        if watched in kept.outcomes:
            raise StoreError(reason=f"run {run} already read {company.name}")
        kept.outcomes[watched] = outcome
        kept.at[watched] = at

    def keep(
        self, *, run: int, company: Company, postings: Sequence[Posting], at: datetime
    ) -> Figures:
        refuse_what_cannot_be_kept(company=company, postings=postings, at=at)
        self.run(number=run)
        before: dict[str, Kept] = self.postings.get(self.watched(company=company), {})
        after: dict[str, Kept] = dict(before)
        new = changed = back = 0
        for posting in postings:
            known: Kept | None = before.get(posting.source_id)
            if known is None:
                first: Version = Version(
                    number=1, posting=posting, first_seen_at=at, last_seen_at=at
                )
                after[posting.source_id] = Kept(
                    source_id=posting.source_id,
                    first_seen_at=at,
                    last_seen_at=at,
                    versions=(first,),
                )
                new += 1
                continue
            last: Version = known.versions[-1]
            if known.gone_at is not None:
                back += 1
            if last.posting.content_hash == posting.content_hash:
                seen: Version = last.model_copy(update={"last_seen_at": at})
                versions: tuple[Version, ...] = (*known.versions[:-1], seen)
            else:
                following: Version = Version(
                    number=last.number + 1,
                    posting=posting,
                    first_seen_at=at,
                    last_seen_at=at,
                )
                versions = (*known.versions, following)
                changed += 1
            after[posting.source_id] = known.model_copy(
                update={"last_seen_at": at, "gone_at": None, "versions": versions}
            )
        shown: set[str] = {posting.source_id for posting in postings}
        gone: int = 0
        for source_id, known in before.items():
            if source_id not in shown and known.gone_at is None:
                after[source_id] = known.model_copy(update={"gone_at": at})
                gone += 1
        figures: Figures = Figures(
            read=len(postings), new=new, changed=changed, gone=gone, back=back
        )
        # the answer is kept whole or not at all: nothing was written until here
        self.outcome(run=run, company=company, outcome=figures, at=at)
        self.postings[self.watched(company=company)] = after
        return figures

    def keep_failure(
        self,
        *,
        run: int,
        company: Company,
        error: SourceError | StoreError,
        at: datetime,
    ) -> None:
        aware(at=at)
        self.outcome(run=run, company=company, outcome=error, at=at)

    def streak(self, *, company: Company) -> Streak | None:
        watched: Watched = self.watched(company=company)
        failures: int = 0
        last_read_at: datetime | None = None
        # the runs in the order they started, as their numbers say
        for _, run in sorted(self.runs.items()):
            if watched not in run.outcomes:
                continue
            if isinstance(run.outcomes[watched], Figures):
                failures = 0
                last_read_at = run.at[watched]
            else:
                failures += 1
        return Streak(runs=failures, last_read_at=last_read_at) if failures else None

    def kept(self, *, company: Company) -> Sequence[Kept]:
        return list(self.postings.get(self.watched(company=company), {}).values())
