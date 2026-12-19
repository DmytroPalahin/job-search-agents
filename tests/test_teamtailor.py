"""The connector of Teamtailor: which element of its feed becomes which field.

The answers are invented, in the shape the RSS feed of a career site has
(`tests/answers/teamtailor/`); what every connector owes the port is in
`tests/test_connectors.py`.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from defusedxml.ElementTree import fromstring
import pytest

from hustleops.adapters.sources.teamtailor import (
    Teamtailor,
    TeamtailorSettings,
    as_json,
)
from hustleops.domain.errors import SourceUnavailableError, UnexpectedAnswerError
from hustleops.domain.watchlist import Company
from tests.boards import Board, TeamtailorBoard, a_connector_told, feed_of
from tests.fakes import Reply, Routes, a_client_on, recorded

if TYPE_CHECKING:
    from collections.abc import Sequence

    from hustleops.domain.posting import Posting

SITE = "https://wonka-energy-example.teamtailor.com"
RULES = f"{SITE}/robots.txt"
FEED = f"{SITE}/jobs.rss"
HEAD = '<rss version="2.0" xmlns:tt="https://teamtailor.com/locations"><channel>'
FOOT = "</channel></rss>"


def page(*, offset: int) -> str:
    """The address of the page of the feed that starts at this offset."""
    return f"{FEED}?offset={offset}&per_page=100"


def many(*, board: Board, count: int) -> None:
    """Give a board this many postings, each with a guid of its own."""
    board.postings[:] = [
        board.postings[0] | {"guid": f"guid-{number}", "title": f"Engineer {number}"}
        for number in range(count)
    ]


def read(*, body: bytes) -> Sequence[Posting]:
    """What the connector returns for the company of the example, on this feed."""
    board: Board = TeamtailorBoard()
    routes: Routes = Routes(board.replies() | {page(offset=0): Reply(body=body)})
    client, _ = a_client_on(routes)
    return Teamtailor(client=client).postings(company=board.company)


def test_the_connector_is_named_as_the_watchlist_names_it() -> None:
    assert Teamtailor.name == "teamtailor"
    assert Teamtailor.settings is TeamtailorSettings
    assert set(TeamtailorSettings.model_fields) == {"site"}
    # the career site of the company is what is read: under its rules
    assert Teamtailor.on_a_site is True


def test_the_feed_is_asked_on_the_site_of_the_company_after_its_rules() -> None:
    board: Board = TeamtailorBoard()
    connector, routes, _ = board.connector()
    connector.postings(company=board.company)
    assert routes.asked == [RULES, f"{FEED}?offset=0&per_page=100"]


def test_a_company_whose_site_is_on_its_own_domain_is_asked_there() -> None:
    own = "https://jobs.wonka-energy.example"
    routes: Routes = Routes(
        {
            f"{own}/robots.txt": Reply(status=404),
            f"{own}/jobs.rss?offset=0&per_page=100": Reply(
                body=recorded(connector="teamtailor", case="usual")
            ),
        }
    )
    client, _ = a_client_on(routes)
    company: Company = Company(
        name="Wonka Energy",
        connector="teamtailor",
        settings={"site": "jobs.wonka-energy.example"},
    )
    assert len(Teamtailor(client=client).postings(company=company)) == 2
    assert routes.asked == [
        f"{own}/robots.txt",
        f"{own}/jobs.rss?offset=0&per_page=100",
    ]


# an item of the feed, kept as JSON


def test_an_item_of_the_feed_is_kept_as_an_object_each_element_under_its_name() -> None:
    """A posting is kept as JSON, and a feed is XML: an element is its text, the
    elements Teamtailor adds keep their prefix, and the places are a list.
    """
    first, second = read(body=recorded(connector="teamtailor", case="usual"))
    assert first.raw == {
        "title": "Grid Forecasting Engineer",
        "description": (
            "<p>Wonka Energy sells the power of the wind, and has to know tomorrow "
            "how much of it there will be.</p><p>You build the forecast the traders "
            "<strong>trust</strong>.</p><ul><li>Python, and statistics you can "
            "explain</li></ul>"
        ),
        "pubDate": "Tue, 01 Dec 2026 09:30:00 +0100",
        "link": f"{SITE}/jobs/5100101-grid-forecasting-engineer",
        "remoteStatus": "hybrid",
        "guid": "3d6f0c1e-8a54-4b2f-9e17-6c0a2b7d0101",
        "tt:locations": [
            {
                "tt:name": "Gothenburg office",
                "tt:address": "1 Example Street",
                "tt:zip": "411 00",
                "tt:city": "Gothenburg",
                "tt:country": "Sweden",
            }
        ],
        "tt:department": "Engineering",
        "tt:role": "Forecasting",
        # an element left empty
        "tt:division": None,
    }
    places: Any = second.raw["tt:locations"]
    assert [place["tt:city"] for place in places] == ["Gothenburg", "Copenhagen"]


def test_one_place_is_a_list_of_one_and_an_element_written_twice_a_list() -> None:
    feed: str = (
        f"{HEAD}<item><guid>1</guid><category>a</category><category>b</category>"
        "<tt:locations><tt:location><tt:city>Lund</tt:city></tt:location>"
        f"</tt:locations></item>{FOOT}"
    )
    item = next(fromstring(feed).iter("item"))
    assert as_json(element=item) == {
        "guid": "1",
        "category": ["a", "b"],
        "tt:locations": [{"tt:city": "Lund"}],
    }


def test_the_feed_a_test_writes_reads_as_the_recorded_one() -> None:
    """The tests change the postings of a board and write its feed again: what
    they write holds what the recorded feed holds.
    """
    board: Board = TeamtailorBoard()
    written = fromstring(feed_of(items=board.postings))
    assert [as_json(element=item) for item in written.iter("item")] == board.postings
    assert [posting.raw for posting in board.read()] == [
        posting.raw
        for posting in read(body=recorded(connector="teamtailor", case="usual"))
    ]


# which element becomes which field


def test_a_posting_takes_its_fields_from_the_elements_of_the_feed() -> None:
    first, second = TeamtailorBoard().read()
    assert first.source == "teamtailor"
    assert first.source_id == "3d6f0c1e-8a54-4b2f-9e17-6c0a2b7d0101"
    assert first.company == "Wonka Energy"
    assert first.title == "Grid Forecasting Engineer"
    assert first.place == "Gothenburg, Sweden"
    assert first.url == f"{SITE}/jobs/5100101-grid-forecasting-engineer"
    # the feed says when a job was published, and not when it last changed
    assert first.updated_at is None
    assert second.source_id == "b81a2f4d-0c63-47e9-a5d2-1f9e3c6a0102"
    # what the feed escapes is read back
    assert second.title == "Platform Engineer, Metering & Billing"
    # every place of a job that names several
    assert second.place == "Gothenburg, Sweden; Copenhagen, Denmark"


def test_the_text_is_the_description_with_its_markup() -> None:
    first, second = TeamtailorBoard().read()
    assert first.text.startswith("<p>Wonka Energy sells the power of the wind")
    assert first.text.endswith(
        "<ul><li>Python, and statistics you can explain</li></ul>"
    )
    assert '<a href="https://wonka-energy.example/platform">' in second.text


def test_the_date_is_read_as_a_feed_writes_it() -> None:
    board: Board = TeamtailorBoard()
    assert board.postings[0]["pubDate"] == "Tue, 01 Dec 2026 09:30:00 +0100"
    first, second = board.read()
    assert first.published_at == datetime(2026, 12, 1, 8, 30, tzinfo=UTC)
    assert second.published_at == datetime(2026, 12, 9, 13, 5, 12, tzinfo=UTC)


@pytest.mark.parametrize(
    argnames=("places", "place"),
    argvalues=[
        ([{"tt:city": "Lund"}], "Lund"),
        ([{"tt:country": "Sweden", "tt:city": None}], "Sweden"),
        ([{"tt:name": "The Nordics", "tt:city": " "}], "The Nordics"),
        # the name of an office is not where it is, when the feed says where
        ([{"tt:name": "Head office", "tt:city": "Lund"}], "Lund"),
        ([None, {"tt:city": "Lund", "tt:country": "Sweden"}], "Lund, Sweden"),
        # two offices in one city are one place
        (
            [
                {"tt:name": "North office", "tt:city": "Lund", "tt:country": "Sweden"},
                {"tt:name": "South office", "tt:city": "Lund", "tt:country": "Sweden"},
                {"tt:city": "Malmö", "tt:country": "Sweden"},
            ],
            "Lund, Sweden; Malmö, Sweden",
        ),
        ([{"tt:zip": "411 00"}], None),
        ([None], None),
        (None, None),
    ],
    ids=[
        "a city without a country",
        "a country without a city",
        "a place that has only a name",
        "an office with a name and a city",
        "a place left empty, then one that is not",
        "two offices in one city",
        "a place that says nothing",
        "a place left empty",
        "no place",
    ],
)
def test_the_place_is_the_city_and_the_country_of_each_place(
    places: Any, place: str | None
) -> None:
    board: Board = TeamtailorBoard()
    board.postings[0]["tt:locations"] = places
    assert board.read()[0].place == place


def test_a_job_without_its_places_or_its_date_is_still_one() -> None:
    board: Board = TeamtailorBoard()
    del board.postings[0]["tt:locations"]
    del board.postings[0]["pubDate"]
    first: Posting = board.read()[0]
    assert first.place is None
    assert first.published_at is None
    assert first.title == "Grid Forecasting Engineer"


@pytest.mark.parametrize(
    argnames=("key", "value", "said"),
    argvalues=[
        (
            "pubDate",
            "yesterday",
            "pubDate: a date of a feed is written as Tue, 01 Dec 2026 09:30:00 +0100",
        ),
        (
            "pubDate",
            "Tue, 01 Dec 2026 09:30:00 -0000",
            "pubDate: Input should have timezone info",
        ),
        ("pubDate", {"day": "1"}, "pubDate: Input should be a valid datetime"),
        ("guid", None, "guid: Input should be a valid string"),
        ("guid", {"part": "1"}, "guid: Input should be a valid string"),
        ("description", None, "description: Input should be a valid string"),
        ("description", "  ", "text: String should match pattern '\\S'"),
        ("title", ["One", "Two"], "title: Input should be a valid string"),
        (
            "tt:locations",
            [{"tt:city": {"tt:name": "Lund"}}],
            "tt:locations.0.tt:city: Input should be a valid string",
        ),
    ],
    ids=[
        "a date that is not one",
        "a date that names no time zone",
        "a date that holds elements",
        "an identifier left empty",
        "an identifier that holds elements",
        "no text",
        "a text with nothing in it",
        "two titles",
        "a city that holds elements",
    ],
)
def test_an_element_in_another_shape_refuses_the_answer(
    key: str, value: Any, said: str
) -> None:
    board: Board = TeamtailorBoard()
    board.postings[1][key] = value
    with pytest.raises(UnexpectedAnswerError) as raised:
        board.read()
    assert raised.value.reason.startswith("posting 2")
    assert said in raised.value.reason


def test_a_posting_that_cannot_be_read_is_named_by_its_guid() -> None:
    board: Board = TeamtailorBoard()
    del board.postings[1]["link"]
    with pytest.raises(UnexpectedAnswerError) as raised:
        board.read()
    assert raised.value.reason == (
        "posting 2 (id b81a2f4d-0c63-47e9-a5d2-1f9e3c6a0102): link: this key is missing"
    )


# the pages of the feed


@pytest.mark.parametrize(
    argnames=("count", "offsets"),
    argvalues=[
        (99, [0]),
        # a page that is full may be the last one: only the next page says so
        (100, [0, 100]),
        (130, [0, 100]),
        (200, [0, 100, 200]),
        (230, [0, 100, 200]),
    ],
)
def test_the_feed_is_read_page_after_page_until_one_is_not_full(
    count: int, offsets: list[int]
) -> None:
    board: Board = TeamtailorBoard()
    many(board=board, count=count)
    connector, routes, clock = board.connector()
    postings: Sequence[Posting] = connector.postings(company=board.company)
    assert [posting.source_id for posting in postings] == [
        f"guid-{number}" for number in range(count)
    ]
    assert routes.asked == [RULES, *(page(offset=offset) for offset in offsets)]
    # at the pace of the client: a second between two requests to the site
    assert clock.waits == [1.0] * len(offsets)


def test_a_job_that_comes_back_on_the_next_page_is_kept_once() -> None:
    """A job published while the feed is read pushes every other one place down:
    the last of a page is the first of the next.
    """
    board: Board = TeamtailorBoard()
    many(board=board, count=130)
    routes: Routes = Routes(
        board.replies()
        | {page(offset=100): Reply(body=feed_of(items=board.postings[99:]))}
    )
    client, _ = a_client_on(routes)
    postings: Sequence[Posting] = Teamtailor(client=client).postings(
        company=board.company
    )
    assert [posting.source_id for posting in postings] == [
        f"guid-{number}" for number in range(130)
    ]


def test_a_job_that_comes_back_in_other_words_refuses_the_answer() -> None:
    board: Board = TeamtailorBoard()
    many(board=board, count=130)
    again: dict[str, Any] = board.postings[99] | {"title": "Another Title"}
    routes: Routes = Routes(
        board.replies()
        | {page(offset=100): Reply(body=feed_of(items=[again, *board.postings[100:]]))}
    )
    client, _ = a_client_on(routes)
    with pytest.raises(UnexpectedAnswerError) as raised:
        Teamtailor(client=client).postings(company=board.company)
    assert raised.value.reason == (
        "postings 100 and 101 have the same identifier (guid-99)"
    )


def test_a_site_that_answers_every_page_with_the_same_one_is_refused() -> None:
    """A site that does not know `offset` would be read without an end."""
    board: Board = TeamtailorBoard()
    many(board=board, count=100)
    full: Reply = board.replies()[page(offset=0)]
    routes: Routes = Routes(board.replies() | {page(offset=100): full})
    client, _ = a_client_on(routes)
    with pytest.raises(UnexpectedAnswerError) as raised:
        Teamtailor(client=client).postings(company=board.company)
    assert raised.value.reason == (
        "the page at offset 100 shows nothing the pages before it did not: the "
        "source does not turn its pages"
    )
    assert routes.asked == [RULES, page(offset=0), page(offset=100)]


def test_a_page_that_fails_refuses_the_company_whole() -> None:
    """The first hundred jobs are not kept as if they were all of them."""
    board: Board = TeamtailorBoard()
    many(board=board, count=130)
    routes: Routes = Routes(board.replies() | {page(offset=100): Reply(status=500)})
    client, _ = a_client_on(routes)
    with pytest.raises(SourceUnavailableError) as raised:
        Teamtailor(client=client).postings(company=board.company)
    assert raised.value.reason == "the source answered 500, asked 4 times"


def test_a_posting_of_a_later_page_is_named_by_its_place_in_the_whole_feed() -> None:
    board: Board = TeamtailorBoard()
    many(board=board, count=130)
    del board.postings[104]["title"]
    with pytest.raises(UnexpectedAnswerError) as raised:
        board.read()
    assert raised.value.reason == (
        "posting 105 (id guid-104): title: this key is missing"
    )


# a feed that is not one


@pytest.mark.parametrize(
    argnames="body",
    argvalues=[
        b"",
        b"\xff\xfe",
        b"{}",
        b"Maintenance",
        b"<rss><channel>",
        b"<html><body><br></body></html>",
        b"<rss><channel><item><title>A & B</title></item></channel></rss>",
    ],
    ids=[
        "nothing",
        "bytes that are no text",
        "JSON",
        "a sentence",
        "a feed that is cut",
        "a page of the web",
        "an ampersand that is not escaped",
    ],
)
def test_an_answer_that_is_not_xml_is_an_unexpected_answer(body: bytes) -> None:
    connector, _, _ = a_connector_told("teamtailor", Reply(body=body))
    with pytest.raises(UnexpectedAnswerError) as raised:
        connector.postings(company=TeamtailorBoard().company)
    assert raised.value.reason == "the answer is not XML"


@pytest.mark.parametrize(
    argnames="body",
    argvalues=[
        (
            b'<!DOCTYPE rss [<!ENTITY job "Engineer">]>'
            b"<rss><channel><item><title>&job;</title></item></channel></rss>"
        ),
        (
            b'<!DOCTYPE rss [<!ENTITY file SYSTEM "file:///etc/hostname">]>'
            b"<rss><channel><item><title>&file;</title></item></channel></rss>"
        ),
        (
            b'<!DOCTYPE rss [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;">]>'
            b"<rss><channel><item><title>&b;&b;&b;</title></item></channel></rss>"
        ),
        b'<!DOCTYPE rss SYSTEM "https://elsewhere.example/rss.dtd"><rss><channel/></rss>',
    ],
    ids=[
        "an entity of its own",
        "an entity that names a file",
        "entities that grow",
        "a document type that is fetched",
    ],
)
def test_a_feed_with_a_document_type_of_its_own_is_refused_unread(
    body: bytes,
) -> None:
    """A feed is text nobody of the project wrote. A document type is how such a
    text makes its reader open a file, ask an address or fill the memory: the feed
    of a career site has none, and one that has is not read (ADR-0028).
    """
    connector, _, _ = a_connector_told("teamtailor", Reply(body=body))
    with pytest.raises(UnexpectedAnswerError) as raised:
        connector.postings(company=TeamtailorBoard().company)
    assert raised.value.reason == (
        "the answer is XML with a document type or entities of its own"
    )


@pytest.mark.parametrize(
    argnames=("body", "reason"),
    argvalues=[
        (
            "<html><body>Maintenance</body></html>",
            "the answer is not a feed with a `channel`",
        ),
        ("<rss/>", "the answer is not a feed with a `channel`"),
        (
            "<rss><item><guid>1</guid></item></rss>",
            "the answer is not a feed with a `channel`",
        ),
        ("<feed><channel/></feed>", "the answer is not a feed with a `channel`"),
        (f"{HEAD}<item/>{FOOT}", "posting 1 is not an object"),
        (f"{HEAD}<item>a job</item>{FOOT}", "posting 1 is not an object"),
        (
            f"{HEAD}<item><guid>1</guid></item>{FOOT}",
            "posting 1 (id 1): title: this key is missing (and 2 more)",
        ),
    ],
    ids=[
        "a page of the web",
        "a feed with nothing in it",
        "items outside a channel",
        "a channel outside a feed",
        "an item left empty",
        "an item that is a text",
        "an item that is only an identifier",
    ],
)
def test_xml_in_another_shape_is_an_unexpected_answer(body: str, reason: str) -> None:
    with pytest.raises(UnexpectedAnswerError) as raised:
        read(body=body.encode())
    assert raised.value.reason == reason


def test_what_stands_around_the_items_of_a_feed_is_not_a_posting() -> None:
    """The channel names itself and links to the site: only its items are jobs."""
    feed: str = (
        f"{HEAD}<title>Wonka Energy</title><link>{SITE}/jobs</link>"
        "<image><title>Wonka Energy</title></image>"
        f"{FOOT}"
    )
    assert list(read(body=feed.encode())) == []
