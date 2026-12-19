"""The connector of Recruitee: which key of its answer becomes which field.

The answers are invented, in the shape the Careers Site API gives
(`tests/answers/recruitee/`); what every connector owes the port is in
`tests/test_connectors.py`.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any

import pytest

from hustleops.adapters.sources.recruitee import Recruitee, RecruiteeSettings
from hustleops.domain.errors import SourceRefusedError, UnexpectedAnswerError
from hustleops.domain.watchlist import Company
from tests.boards import Board, a_board, a_connector_told
from tests.fakes import Reply, Routes, a_client_on

if TYPE_CHECKING:
    from collections.abc import Sequence

    from hustleops.domain.posting import Posting

SITE = "https://vandelay-health-example.recruitee.com"


def test_the_connector_is_named_as_the_watchlist_names_it() -> None:
    assert Recruitee.name == "recruitee"
    assert Recruitee.settings is RecruiteeSettings
    assert set(RecruiteeSettings.model_fields) == {"site"}
    # the career site of the company is what is read: under its rules
    assert Recruitee.on_a_site is True


def test_the_offers_are_asked_on_the_site_of_the_company_after_its_rules() -> None:
    board: Board = a_board("recruitee")
    connector, routes, _ = board.connector()
    connector.postings(company=board.company)
    assert routes.asked == [f"{SITE}/robots.txt", f"{SITE}/api/offers/"]


def test_a_company_whose_site_is_on_its_own_domain_is_asked_there() -> None:
    board: Board = a_board("recruitee")
    own = "https://careers.vandelay-health.example"
    usual: dict[str, Reply] = board.answers()
    routes: Routes = Routes(
        {
            f"{own}/robots.txt": Reply(status=404),
            f"{own}/api/offers/": usual[f"{SITE}/api/offers/"],
        }
    )
    client, _ = a_client_on(routes)
    company: Company = Company(
        name="Vandelay Health",
        connector="recruitee",
        settings={"site": "careers.vandelay-health.example"},
    )
    assert len(Recruitee(client=client).postings(company=company)) == 2
    assert routes.asked == [f"{own}/robots.txt", f"{own}/api/offers/"]


def test_a_posting_takes_its_fields_from_the_keys_of_recruitee() -> None:
    first, second = a_board("recruitee").read()
    assert first.source == "recruitee"
    # the identifier is a number at the source, and a text in the domain
    assert first.source_id == "2190101"
    assert first.company == "Vandelay Health"
    assert first.title == "Data Engineer, Claims"
    assert first.place == "Utrecht, Netherlands"
    assert first.url == f"{SITE}/o/data-engineer-claims"
    assert second.source_id == "2190102"
    assert second.title == "Backend Developer, Member Portal"
    assert second.place == "Ghent, Belgium"


def test_the_dates_are_read_as_recruitee_writes_them() -> None:
    board: Board = a_board("recruitee")
    assert board.postings[0]["published_at"] == "2026-12-01 09:30:00 UTC"
    assert board.postings[0]["updated_at"] == "2026-12-10 14:00:00 UTC"
    first, second = board.read()
    assert first.published_at == datetime(2026, 12, 1, 9, 30, tzinfo=UTC)
    assert first.updated_at == datetime(2026, 12, 10, 14, 0, tzinfo=UTC)
    assert second.published_at == second.updated_at
    assert second.published_at == datetime(2026, 12, 4, 8, 0, tzinfo=UTC)


def test_a_date_written_as_the_web_writes_it_is_read_too() -> None:
    board: Board = a_board("recruitee")
    board.postings[0]["published_at"] = "2026-12-01T09:30:00+02:00"
    assert board.read()[0].published_at == datetime(
        2026, 12, 1, 9, 30, tzinfo=timezone(offset=timedelta(hours=2))
    )


def test_the_text_is_the_description_and_then_the_requirements() -> None:
    first, second = a_board("recruitee").read()
    assert first.text == (
        "<p>Vandelay Health pays back what its members spend on care. A claim that "
        "waits is a member who waits.</p><p>You build the pipelines the claims "
        "travel through.</p>\n"
        "<ul><li>Python and SQL</li><li>You have run a pipeline somebody else "
        "depended on</li></ul>"
    )
    # an offer whose requirements are left empty
    assert second.text == (
        "<p>The portal is where a member sees what was paid, and why. You keep it "
        "<em>true</em> and fast.</p><p>The team writes about its work at "
        '<a href="https://vandelay-health.example/tech">'
        "vandelay-health.example/tech</a>.</p>"
    )


def test_an_offer_that_is_only_requirements_has_them_as_its_text() -> None:
    board: Board = a_board("recruitee")
    board.postings[0]["description"] = "  "
    assert board.read()[0].text == (
        "<ul><li>Python and SQL</li><li>You have run a pipeline somebody else "
        "depended on</li></ul>"
    )


@pytest.mark.parametrize(argnames="nothing", argvalues=["", "  \n", None])
def test_an_offer_with_no_text_at_all_refuses_the_answer(nothing: Any) -> None:
    """The domain has no posting without a text, and nothing is dropped without a
    word (ADR-0020).
    """
    board: Board = a_board("recruitee")
    board.postings[1] |= {"description": nothing, "requirements": nothing}
    with pytest.raises(UnexpectedAnswerError) as raised:
        board.read()
    assert raised.value.reason == (
        "posting 2 (id 2190102): text: String should match pattern '\\S'"
    )


@pytest.mark.parametrize(
    argnames=("change", "place"),
    argvalues=[
        (
            {
                "locations": [
                    {"city": "Utrecht", "country": "Netherlands"},
                    {"city": "Ghent", "country": "Belgium"},
                ]
            },
            "Utrecht, Netherlands; Ghent, Belgium",
        ),
        # two offices in one city are one place
        (
            {
                "locations": [
                    {
                        "name": "North office",
                        "city": "Utrecht",
                        "country": "Netherlands",
                    },
                    {
                        "name": "South office",
                        "city": "Utrecht",
                        "country": "Netherlands",
                    },
                    {"city": "Ghent", "country": "Belgium"},
                ]
            },
            "Utrecht, Netherlands; Ghent, Belgium",
        ),
        ({"locations": [{"city": "Utrecht", "country": ""}]}, "Utrecht"),
        ({"locations": [{"city": None, "country": "Netherlands"}]}, "Netherlands"),
        (
            {"locations": [{"name": "Anywhere in the Benelux", "city": " "}]},
            "Anywhere in the Benelux",
        ),
        # a place that says nothing is skipped: the next one is the place
        (
            {"locations": [{"name": ""}, {"city": "Ghent", "country": "Belgium"}]},
            "Ghent, Belgium",
        ),
        # an offer without its list of places has those written on the offer
        ({"locations": []}, "Utrecht, Netherlands"),
        ({"locations": [{}]}, "Utrecht, Netherlands"),
        (
            {"locations": [], "city": None, "country": None},
            "Utrecht, Netherlands",
        ),
        (
            {"locations": [], "city": "", "country": "", "location": "Remote job"},
            "Remote job",
        ),
    ],
    ids=[
        "several places",
        "two offices in one city",
        "a city without a country",
        "a country without a city",
        "a place that has only a name",
        "a place that says nothing, then one that does",
        "no list of places",
        "a list of places that say nothing",
        "the place as one text",
        "the words of the company for a place",
    ],
)
def test_the_place_is_each_place_of_the_offer_or_what_the_offer_writes(
    change: dict[str, Any], place: str
) -> None:
    board: Board = a_board("recruitee")
    board.postings[0] |= change
    assert board.read()[0].place == place


def test_an_offer_without_the_keys_of_its_place_or_of_its_dates_is_still_one() -> None:
    board: Board = a_board("recruitee")
    for key in (
        "locations",
        "city",
        "country",
        "location",
        "published_at",
        "updated_at",
        "requirements",
    ):
        del board.postings[0][key]
    first: Posting = board.read()[0]
    assert first.place is None
    assert first.published_at is None
    assert first.updated_at is None
    assert first.title == "Data Engineer, Claims"


@pytest.mark.parametrize(
    argnames=("key", "value", "said"),
    argvalues=[
        ("id", "k3x7q", "id: Input should be a valid integer"),
        ("published_at", "yesterday", "published_at: Input should be a valid datetime"),
        (
            "published_at",
            "2026-12-01 09:30:00",
            "published_at: Input should have timezone info",
        ),
        ("locations", "Utrecht", "locations: Input should be a valid tuple"),
        (
            "locations",
            [{"city": 7}],
            "locations.0.city: Input should be a valid string",
        ),
        ("description", 7, "description: Input should be a valid string"),
    ],
    ids=[
        "an identifier that is not a number",
        "a date that is not one",
        "a date without its time zone",
        "places that are not a list",
        "a city that is a number",
        "a description that is a number",
    ],
)
def test_a_key_in_another_shape_refuses_the_answer(
    key: str, value: Any, said: str
) -> None:
    board: Board = a_board("recruitee")
    board.postings[1][key] = value
    with pytest.raises(UnexpectedAnswerError) as raised:
        board.read()
    assert raised.value.reason.startswith("posting 2")
    assert said in raised.value.reason


def test_a_site_that_asks_for_the_token_of_the_company_is_a_refusal() -> None:
    """From 10 February 2027 the source answers 401 to a call without the token
    only the company can make (ADR-0030): the run says so, company by company.
    """
    connector, routes, _ = a_connector_told(
        "recruitee", Reply(status=401, body=b'{"error":"Unauthorized"}')
    )
    with pytest.raises(SourceRefusedError) as raised:
        connector.postings(company=a_board("recruitee").company)
    assert raised.value.reason == "the source asks for a login or forbids (401)"
    assert routes.asked == [f"{SITE}/robots.txt", f"{SITE}/api/offers/"]


def test_every_offer_is_returned_in_the_order_of_the_answer() -> None:
    board: Board = a_board("recruitee")
    board.postings.extend(
        board.postings[0] | {"id": 2190200 + number} for number in range(40)
    )
    postings: Sequence[Posting] = board.read()
    assert [posting.source_id for posting in postings] == [
        "2190101",
        "2190102",
        *(str(2190200 + number) for number in range(40)),
    ]
