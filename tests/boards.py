"""The board of the example company at each source, as a test shows it to a connector.

A connector asks one address or several: the rules of a site, the pages of a list,
each posting of it. A test thinks of what a board shows, its postings, each as the
connector keeps it, and of what goes wrong; a `Board` writes the answers of the source
around the postings, at the addresses the connector asks for the company of the
example watchlist.

The postings come from the invented answers of `tests/answers/` (ADR-0018), and every
address here is written whole: it is what the documentation of the source gives, for
the company the example names.
"""

from __future__ import annotations

from html import escape
import json
from typing import TYPE_CHECKING, Any, ClassVar

from defusedxml.ElementTree import fromstring

from hustleops.adapters.sources import CONNECTORS
from hustleops.adapters.sources.teamtailor import as_json
from tests.fakes import ANSWERS, Reply, Routes, a_client_on, example_company, recorded

if TYPE_CHECKING:
    from collections.abc import Sequence

    from hustleops.adapters.sources.connector import Connector
    from hustleops.domain.posting import Posting
    from hustleops.domain.watchlist import Company
    from tests.fakes import Clock


class Board:
    """The board of the example company at one source: what it shows, and what the
    source answers when a connector asks for it.
    """

    # the connector that reads it
    name: ClassVar[str]
    # the keys of a posting, as the connector keeps it, that hold its identifier,
    # its title and its address
    identifier: ClassVar[str] = "id"
    title: ClassVar[str]
    address: ClassVar[str]
    # what a key the source adds next year may hold, as the connector then keeps it
    added: ClassVar[Any] = {"anything": [1, None, "at all"]}
    # the address of the `robots.txt` of the site and what a site of this kind
    # writes there, for a source that is read on the site of the company
    rules: ClassVar[tuple[str, str] | None] = None

    def __init__(self, *, case: str = "usual") -> None:
        self.company: Company = example_company(connector=self.name)
        # the postings the board shows, each as the connector keeps it: a test
        # changes them, and the answers of the source follow
        self.postings: list[dict[str, Any]] = self.shown(
            body=recorded(connector=self.name, case=case)
        )

    def shown(self, *, body: bytes) -> list[dict[str, Any]]:
        """The postings of a recorded answer, each as the connector keeps it."""
        raise NotImplementedError

    def answers(self) -> dict[str, Reply]:
        """What the source answers about the company, by address, in the order a
        connector asks them.
        """
        raise NotImplementedError

    def replies(self) -> dict[str, Reply]:
        """The same, after the rules of the site when the source is read on one."""
        if self.rules is None:
            return self.answers()
        address, text = self.rules
        return {address: Reply(body=text.encode())} | self.answers()

    @property
    def asked(self) -> list[str]:
        """The addresses a connector asks to read the board, in order."""
        return list(self.replies())

    @property
    def first(self) -> str:
        """The first address of the source itself: the one its documentation gives
        for the postings of a company.
        """
        return next(iter(self.answers()))

    def connector(self) -> tuple[Connector, Routes, Clock]:
        """The connector of the source, on a network that shows this board."""
        routes: Routes = Routes(self.replies())
        client, clock = a_client_on(routes)
        return CONNECTORS[self.name](client=client), routes, clock

    def read(self) -> Sequence[Posting]:
        """What the connector returns for the company of the example."""
        connector, _, _ = self.connector()
        return connector.postings(company=self.company)


class OneAnswer(Board):
    """The board of a source that answers in one request, with JSON: its postings
    are a list of the answer, or the answer itself.
    """

    # the address the source documents, for the company of the example
    url: ClassVar[str]
    # the key of the answer that holds the postings; None when the answer is the list
    under: ClassVar[str | None]

    def shown(self, *, body: bytes) -> list[dict[str, Any]]:
        # the whole answer, kept: the postings are a part of it, changed in place
        self.answer: Any = json.loads(body)
        return self.answer if self.under is None else self.answer[self.under]

    def answers(self) -> dict[str, Reply]:
        return {self.url: Reply(body=json.dumps(obj=self.answer).encode())}


class GreenhouseBoard(OneAnswer):
    name = "greenhouse"
    title = "title"
    address = "absolute_url"
    url = (
        "https://boards-api.greenhouse.io/v1/boards/acme-robotics-example/jobs"
        "?content=true"
    )
    under = "jobs"


class LeverBoard(OneAnswer):
    name = "lever"
    title = "text"
    address = "hostedUrl"
    url = "https://api.lever.co/v0/postings/globex-analytics-example?mode=json"
    under = None


class AshbyBoard(OneAnswer):
    name = "ashby"
    title = "title"
    address = "jobUrl"
    url = "https://api.ashbyhq.com/posting-api/job-board/initech-cloud-example"
    under = "jobs"


class RecruiteeBoard(OneAnswer):
    name = "recruitee"
    title = "title"
    address = "careers_url"
    url = "https://vandelay-health-example.recruitee.com/api/offers/"
    under = "offers"
    rules = (
        "https://vandelay-health-example.recruitee.com/robots.txt",
        (
            "User-Agent: *\n"
            "Disallow: /v/\n"
            "Sitemap: https://vandelay-health-example.recruitee.com/sitemap.xml\n"
        ),
    )


class SmartRecruitersBoard(Board):
    """The board of a source that lists its postings without their text, and gives
    each of them whole at an address of its own.
    """

    name = "smartrecruiters"
    title = "name"
    address = "postingUrl"
    api = "https://api.smartrecruiters.com/v1/companies/hooli-freight-example/postings"
    # what a posting shows at its own address and not in the list: its text, and
    # the addresses of its page
    whole_only: ClassVar[frozenset[str]] = frozenset(
        {"postingUrl", "applyUrl", "active", "jobAd"}
    )

    def shown(self, *, body: bytes) -> list[dict[str, Any]]:
        """Each posting of a recorded list, whole: as its own address shows it."""
        folder = ANSWERS / self.name / "postings"
        return [
            json.loads((folder / f"{listed['id']}.json").read_bytes())
            for listed in json.loads(body)["content"]
        ]

    def listed(self) -> list[dict[str, Any]]:
        """The postings as the list shows them: without their text, each with the
        address the API gives it.
        """
        return [
            {key: value for key, value in posting.items() if key not in self.whole_only}
            | {"ref": f"{self.api}/{posting['id']}"}
            for posting in self.postings
        ]

    def page(self, *, offset: int = 0, total: int | None = None) -> Reply:
        """One page of the list, from this offset, a hundred postings at most."""
        listed: list[dict[str, Any]] = self.listed()
        answer: dict[str, Any] = {
            "offset": offset,
            "limit": 100,
            "totalFound": len(listed) if total is None else total,
            "content": listed[offset : offset + 100],
        }
        return Reply(body=json.dumps(obj=answer).encode())

    def answers(self) -> dict[str, Reply]:
        pages: dict[str, Reply] = {
            f"{self.api}?offset={offset}&limit=100": self.page(offset=offset)
            for offset in range(0, max(len(self.postings), 1), 100)
        }
        return pages | {
            f"{self.api}/{posting['id']}": Reply(body=json.dumps(obj=posting).encode())
            for posting in self.postings
        }


class TeamtailorBoard(Board):
    """The board of a source that answers with a feed: the postings are its items,
    each kept as JSON, and the feed is written again from them.
    """

    name = "teamtailor"
    identifier = "guid"
    title = "title"
    address = "link"
    # a feed holds text and nothing else: a number comes back as it was written
    added: ClassVar[Any] = {"anything": ["1", None, "at all"]}
    site = "https://wonka-energy-example.teamtailor.com"
    rules = (
        f"{site}/robots.txt",
        (
            "User-Agent: aihitdata\n"
            "Disallow: /\n"
            "\n"
            "User-Agent: *\n"
            "Disallow: /app/\n"
            "Disallow: /messages/\n"
            "Disallow: /messenger/\n"
            "Disallow: /facebook/tab/\n"
            "Disallow: /jobs/internal/\n"
            "Content-Signal: search=yes, ai-train=no, ai-input=yes\n"
            f"Sitemap: {site}/sitemap.xml\n"
        ),
    )

    def shown(self, *, body: bytes) -> list[dict[str, Any]]:
        """Each item of a recorded feed, as JSON. What an item becomes is written
        out, key by key, in the tests of the connector.
        """
        items: list[Any] = [
            as_json(element=item) for item in fromstring(body).iter("item")
        ]
        assert all(isinstance(item, dict) for item in items)
        return items

    def page(self, *, offset: int = 0) -> Reply:
        """One page of the feed, from this offset, a hundred items at most."""
        return Reply(body=feed_of(items=self.postings[offset : offset + 100]))

    def answers(self) -> dict[str, Reply]:
        # a page that is full is followed by another, be it empty
        return {
            f"{self.site}/jobs.rss?offset={offset}&per_page=100": self.page(
                offset=offset
            )
            for offset in range(0, len(self.postings) + 1, 100)
        }


def element_of(*, name: str, value: Any) -> str:
    """An element of a feed, written from what a connector keeps of it: the other
    way round of what the connector does.
    """
    if value is None:
        return f"<{name}/>"
    if isinstance(value, list) and name == "tt:locations":
        places: str = "".join(
            element_of(name="tt:location", value=place) for place in value
        )
        return f"<{name}>{places}</{name}>"
    if isinstance(value, list):
        # an element written several times
        return "".join(element_of(name=name, value=one) for one in value)
    if isinstance(value, dict):
        held: str = "".join(
            element_of(name=key, value=one) for key, one in value.items()
        )
        return f"<{name}>{held}</{name}>"
    return f"<{name}>{escape(s=str(object=value), quote=False)}</{name}>"


def feed_of(*, items: Sequence[dict[str, Any]]) -> bytes:
    """A feed of Teamtailor that shows these items."""
    shown: str = "".join(element_of(name="item", value=item) for item in items)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<rss version="2.0" xmlns:tt="https://teamtailor.com/locations"><channel>'
        "<title>Wonka Energy</title>"
        "<description>Jobs at Wonka Energy</description>"
        "<link>https://wonka-energy-example.teamtailor.com/jobs</link>"
        f"{shown}</channel></rss>"
    ).encode()


# the board of the example company, by the name of the connector that reads it
BOARDS: dict[str, type[Board]] = {
    board.name: board
    for board in (
        AshbyBoard,
        GreenhouseBoard,
        LeverBoard,
        RecruiteeBoard,
        SmartRecruitersBoard,
        TeamtailorBoard,
    )
}


def a_board(name: str, *, case: str = "usual") -> Board:
    """The board of the example company at a source, as one of its invented
    answers shows it.
    """
    return BOARDS[name](case=case)


def a_connector_told(
    name: str, reply: Reply | Exception
) -> tuple[Connector, Routes, Clock]:
    """A connector of the registry, on a source that makes this reply to whatever it
    is asked about a company; the rules of the site, when the source is read on one,
    are answered as such a site writes them.
    """
    rules: tuple[str, str] | None = BOARDS[name].rules
    routes: Routes = Routes(
        {} if rules is None else {rules[0]: Reply(body=rules[1].encode())},
        otherwise=reply,
    )
    client, clock = a_client_on(routes)
    return CONNECTORS[name](client=client), routes, clock
