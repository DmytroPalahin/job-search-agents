"""The connector of SmartRecruiters: which key of its answers becomes which field,
and how a list without texts is read, page after page and posting after posting.

The answers are invented, in the shape the Posting API gives
(`tests/answers/smartrecruiters/`); what every connector owes the port is in
`tests/test_connectors.py`.
"""

from __future__ import annotations

from datetime import UTC, datetime
import json
from typing import TYPE_CHECKING, Any

import httpx2
import pytest

from hustleops.adapters.sources.smartrecruiters import (
    SmartRecruiters,
    SmartRecruitersSettings,
)
from hustleops.domain.errors import (
    SourceError,
    SourceRefusedError,
    SourceUnavailableError,
    UnexpectedAnswerError,
    UnknownCompanyError,
)
from hustleops.domain.watchlist import Company
from tests.boards import SmartRecruitersBoard
from tests.fakes import ANSWERS, Reply, Routes, a_client_on, a_connector, recorded

if TYPE_CHECKING:
    from collections.abc import Sequence

    from hustleops.domain.posting import Posting

API = "https://api.smartrecruiters.com/v1/companies/hooli-freight-example/postings"
PAGE = "https://jobs.smartrecruiters.com/hooli-freight-example"
FIRST = "744000099000101"
SECOND = "744000099000102"


def page(*, offset: int) -> str:
    """The address of the page of the list that starts at this offset."""
    return f"{API}?offset={offset}&limit=100"


def many(*, board: SmartRecruitersBoard, count: int) -> None:
    """Give a board this many postings, each with an identifier of its own."""
    board.postings[:] = [
        board.postings[0] | {"id": str(number), "name": f"Engineer {number}"}
        for number in range(count)
    ]


def read(
    *, board: SmartRecruitersBoard, changes: dict[str, Reply | Exception]
) -> tuple[Sequence[Posting], Routes]:
    """What the connector returns for the company of the example, on a network
    that shows a board and answers some addresses otherwise.
    """
    routes: Routes = Routes(board.replies() | changes)
    client, _ = a_client_on(routes)
    connector: SmartRecruiters = SmartRecruiters(client=client)
    return connector.postings(company=board.company), routes


def test_the_connector_is_named_as_the_watchlist_names_it() -> None:
    assert SmartRecruiters.name == "smartrecruiters"
    assert SmartRecruiters.settings is SmartRecruitersSettings
    assert set(SmartRecruitersSettings.model_fields) == {"company", "country"}
    # the source is read on its own host, as it documents: the rules of no site
    assert SmartRecruiters.on_a_site is False


# the answers the tests read


def test_every_posting_of_a_recorded_list_has_its_own_answer_and_no_other() -> None:
    listed: set[str] = {
        posting["id"]
        for case in ("usual", "no-place", "empty", "unknown-company")
        for posting in json.loads(recorded(connector="smartrecruiters", case=case))[
            "content"
        ]
    }
    assert listed == {FIRST, SECOND, "744000099000103"}
    folder = ANSWERS / "smartrecruiters" / "postings"
    assert {file.stem for file in folder.iterdir()} == listed
    for file in folder.iterdir():
        assert json.loads(file.read_bytes())["id"] == file.stem


@pytest.mark.parametrize(argnames="case", argvalues=["usual", "no-place", "empty"])
def test_the_list_a_test_writes_is_the_recorded_one(case: str) -> None:
    """The tests change the postings of a board and write its list again: what
    they write is what the recorded list holds.
    """
    board: SmartRecruitersBoard = SmartRecruitersBoard(case=case)
    assert json.loads(board.page().body) == json.loads(
        recorded(connector="smartrecruiters", case=case)
    )


def test_a_posting_shows_in_the_list_what_it_shows_at_its_own_address() -> None:
    """Without its text and the addresses of its page: the list has none of them."""
    board: SmartRecruitersBoard = SmartRecruitersBoard()
    for listed, whole in zip(board.listed(), board.postings, strict=True):
        assert "jobAd" not in listed
        assert "postingUrl" not in listed
        assert {key: whole[key] for key in listed if key != "ref"} == {
            key: value for key, value in listed.items() if key != "ref"
        }


# a list, then each posting


def test_the_list_is_asked_first_and_then_each_posting_at_its_own_address() -> None:
    board: SmartRecruitersBoard = SmartRecruitersBoard()
    connector, routes, clock = board.connector()
    connector.postings(company=board.company)
    assert routes.asked == [
        f"{API}?offset=0&limit=100",
        f"{API}/{FIRST}",
        f"{API}/{SECOND}",
    ]
    # at the pace of the client: a second between two requests to the source
    assert clock.waits == [1.0, 1.0]


def test_a_posting_takes_its_fields_from_the_keys_of_smartrecruiters() -> None:
    first, second = SmartRecruitersBoard().read()
    assert first.source == "smartrecruiters"
    assert first.source_id == FIRST
    assert first.company == "Hooli Freight"
    assert first.title == "Route Planning Engineer"
    # the place as the source writes it in one text
    assert first.place == "Rotterdam, South Holland, Netherlands"
    assert first.url == f"{PAGE}/{FIRST}-route-planning-engineer"
    assert first.published_at == datetime(2026, 12, 2, 8, 15, tzinfo=UTC)
    # the source says when a posting was released, and not when it last changed
    assert first.updated_at is None
    assert second.source_id == SECOND
    assert second.title == "Data Analyst, Customs"
    # a place without that text: its city, and the code of its country
    assert second.place == "Antwerp, BE"
    assert second.published_at == datetime(2026, 12, 9, 13, 40, tzinfo=UTC)


def test_what_is_kept_of_a_posting_is_what_its_own_address_shows() -> None:
    board: SmartRecruitersBoard = SmartRecruitersBoard()
    first, _ = board.read()
    assert first.raw == board.postings[0]
    assert "jobAd" in first.raw
    assert "ref" not in first.raw


def test_the_text_puts_the_parts_of_a_posting_together_in_the_order_of_its_page() -> (
    None
):
    """Each part under its title: the company, the job, what is asked, the rest."""
    first, second = SmartRecruitersBoard().read()
    assert first.text == (
        "<h3>Company Description</h3>\n"
        "<p>Hooli Freight moves containers between ports and warehouses, and tells "
        "its customers where each one is.</p>\n"
        "<h3>Job Description</h3>\n"
        "<p>Trucks leave late when a route is planned badly. You write what plans "
        "them, and you <strong>measure</strong> what it saves.</p>\n"
        "<h3>Qualifications</h3>\n"
        "<ul><li>Python or Kotlin, in production</li><li>A taste for graphs and "
        "for timetables</li></ul>\n"
        "<h3>Additional Information</h3>\n"
        "<p>Two days a week in Rotterdam. More about the team: "
        '<a href="https://hooli-freight.example/engineering">'
        "hooli-freight.example/engineering</a>.</p>"
    )
    # a part whose text is empty is left out, with its title
    assert second.text.endswith(
        "<h3>Qualifications</h3>\n"
        "<ul><li>SQL you are not afraid to read a year later</li></ul>"
    )


@pytest.mark.parametrize(
    argnames=("sections", "text"),
    argvalues=[
        (
            {"jobDescription": {"title": "Skills & habits", "text": "<p>Read.</p>"}},
            "<h3>Skills &amp; habits</h3>\n<p>Read.</p>",
        ),
        (
            {"jobDescription": {"text": "<p>Read.</p>"}},
            "<p>Read.</p>",
        ),
        (
            {"jobDescription": {"title": "  ", "text": "<p>Read.</p>"}},
            "<p>Read.</p>",
        ),
        (
            {
                "additionalInformation": {"title": "More", "text": "<p>Later.</p>"},
                "companyDescription": None,
                "qualifications": {"title": "Asked", "text": None},
                "jobDescription": {"title": "The job", "text": "<p>Now.</p>"},
                "videos": {"title": "Videos", "urls": []},
            },
            "<h3>The job</h3>\n<p>Now.</p>\n<h3>More</h3>\n<p>Later.</p>",
        ),
    ],
    ids=[
        "a title is text, not markup",
        "a part without a title",
        "a title with nothing in it",
        "the order of the page, whatever the order of the answer",
    ],
)
def test_the_text_is_made_of_the_parts_that_hold_one(
    sections: dict[str, Any], text: str
) -> None:
    board: SmartRecruitersBoard = SmartRecruitersBoard()
    board.postings[0]["jobAd"] = {"sections": sections}
    assert board.read()[0].text == text


def test_a_posting_with_no_text_at_all_refuses_the_answer() -> None:
    """The domain has no posting without a text, and nothing is dropped without a
    word (ADR-0020).
    """
    board: SmartRecruitersBoard = SmartRecruitersBoard()
    board.postings[1]["jobAd"] = {"sections": {"jobDescription": {"text": " "}}}
    with pytest.raises(UnexpectedAnswerError) as raised:
        board.read()
    assert raised.value.reason == (
        f"posting 2 (id {SECOND}): text: String should match pattern '\\S'"
    )


@pytest.mark.parametrize(
    argnames=("location", "place"),
    argvalues=[
        (
            {"city": "Lyon", "region": "Auvergne-Rhône-Alpes", "country": "fr"},
            "Lyon, Auvergne-Rhône-Alpes, FR",
        ),
        ({"city": "Lyon", "country": "fr", "fullLocation": "  "}, "Lyon, FR"),
        ({"city": "", "region": None, "country": "fr"}, "FR"),
        ({"city": "Lyon"}, "Lyon"),
        ({"remote": True}, None),
        ({}, None),
        (None, None),
    ],
    ids=[
        "a city, its region and its country",
        "a text for the place with nothing in it",
        "a country and nothing else",
        "a city and nothing else",
        "remote, and no place",
        "nothing in it",
        "null",
    ],
)
def test_the_place_is_the_text_of_the_source_or_what_it_is_made_of(
    location: Any, place: str | None
) -> None:
    board: SmartRecruitersBoard = SmartRecruitersBoard()
    board.postings[0]["location"] = location
    first, second = board.read()
    assert first.place == place
    assert second.place == "Antwerp, BE"


def test_a_posting_without_its_place_or_its_date_is_still_one() -> None:
    board: SmartRecruitersBoard = SmartRecruitersBoard()
    del board.postings[0]["location"]
    del board.postings[0]["releasedDate"]
    first: Posting = board.read()[0]
    assert first.place is None
    assert first.published_at is None
    assert first.title == "Route Planning Engineer"


@pytest.mark.parametrize(
    argnames=("key", "value", "said"),
    argvalues=[
        ("releasedDate", "yesterday", "releasedDate: Input should be a valid datetime"),
        (
            "releasedDate",
            "2026-12-09T13:40:00",
            "releasedDate: Input should have timezone info",
        ),
        ("jobAd", None, "jobAd: Input should be a valid dictionary"),
        ("jobAd", {}, "jobAd.sections: this key is missing"),
        (
            "jobAd",
            {"sections": {"jobDescription": {"text": 7}}},
            "jobAd.sections.jobDescription.text: Input should be a valid string",
        ),
        ("location", "Antwerp", "location: Input should be a valid dictionary"),
        ("postingUrl", "ftp://elsewhere.example/job", "url: Value error, an address"),
    ],
    ids=[
        "a date that is not one",
        "a date without its time zone",
        "a text that is null",
        "a text without its parts",
        "a part whose text is a number",
        "a place that is a text",
        "an address that is not one of the web",
    ],
)
def test_a_key_in_another_shape_refuses_the_answer(
    key: str, value: Any, said: str
) -> None:
    board: SmartRecruitersBoard = SmartRecruitersBoard()
    board.postings[1][key] = value
    with pytest.raises(UnexpectedAnswerError) as raised:
        board.read()
    assert raised.value.reason.startswith(f"posting 2 (id {SECOND}): ")
    assert said in raised.value.reason


# a company the source does not know


def test_a_company_the_source_does_not_know_reads_as_an_empty_board() -> None:
    """SmartRecruiters answers an identifier it does not know as it answers a
    company without postings: with an empty list, and no error. The connector
    cannot tell them apart, and says so nowhere but in its documents (ADR-0030).
    """
    unknown: bytes = recorded(connector="smartrecruiters", case="unknown-company")
    assert json.loads(unknown) == json.loads(
        recorded(connector="smartrecruiters", case="empty")
    )
    connector, script, _ = a_connector("smartrecruiters", Reply(body=unknown))
    company: Company = Company(
        name="Hooli Freight",
        connector="smartrecruiters",
        settings={"company": "hooli-frieght-example"},
    )
    assert list(connector.postings(company=company)) == []
    assert len(script.requests) == 1


def test_an_address_the_source_does_not_have_is_still_an_unknown_company() -> None:
    board: SmartRecruitersBoard = SmartRecruitersBoard()
    with pytest.raises(UnknownCompanyError):
        read(board=board, changes={page(offset=0): Reply(status=404)})


# the country


@pytest.mark.parametrize(argnames="country", argvalues=["fr", "FR", " Fr "])
def test_a_company_is_read_for_one_country_when_the_watchlist_names_it(
    country: str,
) -> None:
    """Every posting costs a request: a company with offices everywhere is read
    where the person looks for work.
    """
    board: SmartRecruitersBoard = SmartRecruitersBoard()
    listed: str = f"{API}?offset=0&limit=100&country=fr"
    routes: Routes = Routes(
        {listed: board.page()}
        | {
            address: reply
            for address, reply in board.replies().items()
            if address != page(offset=0)
        }
    )
    client, _ = a_client_on(routes)
    company: Company = Company(
        name="Hooli Freight",
        connector="smartrecruiters",
        settings={"company": "hooli-freight-example", "country": country},
    )
    assert len(SmartRecruiters(client=client).postings(company=company)) == 2
    assert routes.asked == [listed, f"{API}/{FIRST}", f"{API}/{SECOND}"]


@pytest.mark.parametrize(
    argnames="country", argvalues=["France", "f", "fra", "f1", "f r", "fr,de", "fr&x=1"]
)
def test_a_country_that_is_not_a_code_is_refused_before_the_source_is_asked(
    country: str,
) -> None:
    connector, script, _ = a_connector("smartrecruiters", Reply())
    company: Company = Company(
        name="Hooli Freight",
        connector="smartrecruiters",
        settings={"company": "hooli-freight-example", "country": country},
    )
    with pytest.raises(UnknownCompanyError) as raised:
        connector.postings(company=company)
    assert raised.value.reason == (
        "its settings are not those of the connector: country: a country is written "
        "as its code of two letters, as fr"
    )
    assert script.requests == []


# the pages of the list


@pytest.mark.parametrize(
    argnames=("count", "offsets"),
    argvalues=[(99, [0]), (100, [0]), (101, [0, 100]), (250, [0, 100, 200])],
)
def test_the_list_is_read_page_after_page_until_its_count_is_reached(
    count: int, offsets: list[int]
) -> None:
    board: SmartRecruitersBoard = SmartRecruitersBoard()
    many(board=board, count=count)
    connector, routes, clock = board.connector()
    postings: Sequence[Posting] = connector.postings(company=board.company)
    assert [posting.source_id for posting in postings] == [
        str(number) for number in range(count)
    ]
    # the whole list first, then each posting, in the order of the list
    assert routes.asked == [
        *(page(offset=offset) for offset in offsets),
        *(f"{API}/{number}" for number in range(count)),
    ]
    assert clock.waits == [1.0] * (len(routes.asked) - 1)


def test_the_country_is_asked_on_every_page() -> None:
    board: SmartRecruitersBoard = SmartRecruitersBoard()
    many(board=board, count=120)
    routes: Routes = Routes(
        {
            f"{page(offset=0)}&country=de": board.page(offset=0),
            f"{page(offset=100)}&country=de": board.page(offset=100),
        },
        otherwise=Reply(status=404),
    )
    client, _ = a_client_on(routes)
    company: Company = Company(
        name="Hooli Freight",
        connector="smartrecruiters",
        settings={"company": "hooli-freight-example", "country": "de"},
    )
    # no posting is found at its own address here: each has left, none is returned
    assert list(SmartRecruiters(client=client).postings(company=company)) == []
    assert routes.asked[:2] == [
        f"{page(offset=0)}&country=de",
        f"{page(offset=100)}&country=de",
    ]
    assert len(routes.asked) == 122


def test_a_list_whose_count_changes_between_two_pages_is_refused() -> None:
    """A posting published or withdrawn while the list is read moves every other
    one: one may have slipped between two pages, and nothing is lost without a
    word (ADR-0029). The next run reads the company again.
    """
    board: SmartRecruitersBoard = SmartRecruitersBoard()
    many(board=board, count=150)
    with pytest.raises(UnexpectedAnswerError) as raised:
        read(
            board=board,
            changes={page(offset=100): board.page(offset=100, total=151)},
        )
    assert raised.value.reason == (
        "the list held 150 postings, then 151: it changed while it was read"
    )


def test_a_list_that_shows_fewer_postings_than_it_counts_is_refused() -> None:
    board: SmartRecruitersBoard = SmartRecruitersBoard()
    many(board=board, count=100)
    empty: Reply = Reply(
        body=json.dumps(
            obj={"offset": 100, "limit": 100, "totalFound": 130, "content": []}
        ).encode()
    )
    with pytest.raises(UnexpectedAnswerError) as raised:
        read(
            board=board,
            changes={
                page(offset=0): board.page(offset=0, total=130),
                page(offset=100): empty,
            },
        )
    assert raised.value.reason == "the list says it holds 130 postings and shows 100"


def test_a_source_that_answers_every_page_with_the_same_one_is_refused() -> None:
    """A source that does not know `offset` would be read without an end."""
    board: SmartRecruitersBoard = SmartRecruitersBoard()
    many(board=board, count=100)
    same: Reply = board.page(offset=0, total=300)
    with pytest.raises(UnexpectedAnswerError) as raised:
        read(board=board, changes={page(offset=0): same, page(offset=100): same})
    assert raised.value.reason == (
        "the page at offset 100 shows nothing the pages before it did not: the "
        "source does not turn its pages"
    )


def test_a_page_that_fails_refuses_the_company_before_any_posting_is_asked() -> None:
    board: SmartRecruitersBoard = SmartRecruitersBoard()
    many(board=board, count=150)
    routes: Routes = Routes(board.replies() | {page(offset=100): Reply(status=403)})
    client, _ = a_client_on(routes)
    with pytest.raises(SourceRefusedError):
        SmartRecruiters(client=client).postings(company=board.company)
    assert routes.asked == [page(offset=0), page(offset=100)]


@pytest.mark.parametrize(
    argnames=("listed", "said"),
    argvalues=[
        ({"name": "Engineer"}, "posting 2: id: this key is missing"),
        ({"id": 7}, "posting 2 (id 7): id: Input should be a valid string"),
        ({"id": None}, "posting 2: id: Input should be a valid string"),
    ],
    ids=["no identifier", "a number for an identifier", "a null for an identifier"],
)
def test_a_posting_of_the_list_without_an_identifier_refuses_the_answer(
    listed: dict[str, Any], said: str
) -> None:
    board: SmartRecruitersBoard = SmartRecruitersBoard()
    shown: list[dict[str, Any]] = [board.listed()[0], listed]
    answer: dict[str, Any] = {
        "offset": 0,
        "limit": 100,
        "totalFound": 2,
        "content": shown,
    }
    with pytest.raises(UnexpectedAnswerError) as raised:
        read(
            board=board,
            changes={page(offset=0): Reply(body=json.dumps(obj=answer).encode())},
        )
    assert raised.value.reason == said


def test_the_identifier_of_a_posting_cannot_lead_to_another_address() -> None:
    """It is written into the address as one piece of its path, whatever the list
    holds.
    """
    board: SmartRecruitersBoard = SmartRecruitersBoard()
    board.postings[:] = [board.postings[0] | {"id": "../../other?x=1#y"}]
    routes: Routes = Routes({page(offset=0): board.page()}, otherwise=Reply(status=404))
    client, _ = a_client_on(routes)
    assert list(SmartRecruiters(client=client).postings(company=board.company)) == []
    asked: httpx2.URL = routes.requests[1].url
    assert asked.host == "api.smartrecruiters.com"
    assert asked.raw_path.decode() == (
        "/v1/companies/hooli-freight-example/postings/..%2F..%2Fother%3Fx%3D1%23y"
    )


# a posting at its own address


def test_a_posting_that_left_between_the_list_and_its_own_address_is_left_out() -> None:
    """A 404 there is a posting that was withdrawn a moment ago: it is gone from
    the site, and the run keeps the others (ADR-0029).
    """
    board: SmartRecruitersBoard = SmartRecruitersBoard()
    gone: Reply = Reply(
        status=404, body=b'{"code":"RESOURCE_NOT_FOUND","message":"Not found"}'
    )
    postings, routes = read(board=board, changes={f"{API}/{FIRST}": gone})
    assert [posting.source_id for posting in postings] == [SECOND]
    # it was asked once, and the next one after it
    assert routes.asked == [page(offset=0), f"{API}/{FIRST}", f"{API}/{SECOND}"]


def test_a_board_whose_every_posting_left_is_an_empty_one() -> None:
    board: SmartRecruitersBoard = SmartRecruitersBoard()
    gone: Reply = Reply(status=404)
    postings, _ = read(
        board=board, changes={f"{API}/{FIRST}": gone, f"{API}/{SECOND}": gone}
    )
    assert list(postings) == []


@pytest.mark.parametrize(
    argnames=("reply", "error", "reason"),
    argvalues=[
        (
            Reply(status=403),
            SourceRefusedError,
            "the source asks for a login or forbids (403)",
        ),
        (
            Reply(status=429),
            SourceRefusedError,
            "the source answered 429, asked 4 times",
        ),
        (
            Reply(status=500),
            SourceUnavailableError,
            "the source answered 500, asked 4 times",
        ),
        (
            httpx2.ReadTimeout("too slow"),
            SourceUnavailableError,
            "the source did not answer in time, asked 4 times",
        ),
        (Reply(status=410), UnexpectedAnswerError, "the source answered 410"),
        (Reply(body=b"<html>"), UnexpectedAnswerError, "the answer is not JSON"),
        (
            Reply(body=b"[]"),
            UnexpectedAnswerError,
            f"posting 2 (id {SECOND}) is not an object",
        ),
        (
            Reply(body=b"{}"),
            UnexpectedAnswerError,
            "posting 2: id: this key is missing (and 3 more)",
        ),
    ],
    ids=[
        "it is forbidden",
        "the source says too often",
        "the server fails",
        "a timeout",
        "a status nobody expects",
        "not JSON",
        "a list",
        "an object with nothing in it",
    ],
)
def test_any_other_failure_at_the_address_of_a_posting_refuses_the_company(
    reply: Reply | Exception, error: type[SourceError], reason: str
) -> None:
    """One posting that cannot be read refuses the whole answer (ADR-0020): the
    first posting was read, and is not returned alone.
    """
    board: SmartRecruitersBoard = SmartRecruitersBoard()
    with pytest.raises(error) as raised:
        read(board=board, changes={f"{API}/{SECOND}": reply})
    assert raised.value.reason == reason
    assert raised.value.source == "smartrecruiters"
    assert raised.value.company == "Hooli Freight"


def test_an_address_that_answers_with_another_posting_refuses_the_answer() -> None:
    board: SmartRecruitersBoard = SmartRecruitersBoard()
    other: Reply = board.replies()[f"{API}/{SECOND}"]
    with pytest.raises(UnexpectedAnswerError) as raised:
        read(board=board, changes={f"{API}/{FIRST}": other})
    assert raised.value.reason == (
        f"posting 1 (id {FIRST}): the source answered with another posting "
        f"(id {SECOND})"
    )
