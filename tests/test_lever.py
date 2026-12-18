"""The connector of Lever: which key of its answer becomes which field.

The answers are invented, in the shape the Postings API gives (`tests/answers/lever/`);
what every connector owes the port is in `tests/test_connectors.py`.
"""

from __future__ import annotations

from datetime import UTC, datetime
import json
from typing import TYPE_CHECKING, Any

import pytest

from hustleops.adapters.sources.lever import Lever, LeverSettings
from hustleops.domain.errors import UnexpectedAnswerError, UnknownCompanyError
from hustleops.domain.watchlist import Company
from tests.fakes import Reply, a_connector, example_company, recorded

if TYPE_CHECKING:
    from collections.abc import Sequence

    from hustleops.domain.posting import Posting


def read(*, answer: Any) -> Sequence[Posting]:
    """What the connector returns for the company of the example, on this answer."""
    connector, _, _ = a_connector("lever", Reply(body=json.dumps(obj=answer).encode()))
    return connector.postings(company=example_company(connector="lever"))


def usual() -> Any:
    return json.loads(recorded(connector="lever", case="usual"))


def test_the_connector_is_named_as_the_watchlist_names_it() -> None:
    assert Lever.name == "lever"
    assert Lever.settings is LeverSettings
    assert set(LeverSettings.model_fields) == {"site", "instance"}


def test_a_posting_takes_its_fields_from_the_keys_of_lever() -> None:
    first, second = read(answer=usual())
    assert first.source == "lever"
    assert first.source_id == "5b1f0c2e-7a34-4d19-9c61-2e8f4a6b7d10"
    assert first.company == "Globex Analytics"
    assert first.title == "Data Engineer"
    assert first.place == "Paris, France"
    assert first.url == (
        "https://jobs.lever.co/globex-analytics-example/"
        "5b1f0c2e-7a34-4d19-9c61-2e8f4a6b7d10"
    )
    # Lever says when a posting was made, and not when it last changed
    assert first.updated_at is None
    assert second.source_id == "c93a7e54-18b2-4f06-a5d7-90e1b2c3d4f5"
    assert second.title == "Analytics Consultant"
    # the first place of a posting that names several
    assert second.place == "Berlin, Germany"


def test_the_date_is_read_from_milliseconds() -> None:
    assert usual()[0]["createdAt"] == 1796117400000
    first, second = read(answer=usual())
    assert first.published_at == datetime(2026, 12, 1, 9, 30, tzinfo=UTC)
    assert second.published_at == datetime(2026, 11, 3, 14, 5, 6, tzinfo=UTC)


def test_the_text_puts_the_pieces_of_a_posting_together_in_the_order_of_its_page() -> (
    None
):
    """The description, each list under its title, the closing text."""
    first, second = read(answer=usual())
    assert first.text == (
        "<div><b>Globex Analytics</b> turns the receipts of shops into forecasts."
        "</div><div>You build the pipelines that carry the data of four hundred "
        "shops, every night.</div><div><br></div>\n"
        "<h3>What you will do</h3>\n"
        "<ul>\n<li>Write pipelines in Python and SQL</li>"
        "<li>Keep them cheap to run</li></ul>\n"
        # the title of a list is text, not markup
        "<h3>Skills &amp; habits</h3>\n"
        "<ul><li>Three years with a warehouse</li>"
        "<li>Tests before a release</li></ul>\n"
        '<div>Read how we work at <a href="https://globex-analytics.example/handbook">'
        "our handbook</a>.</div>"
    )
    # a posting with a description and nothing else
    assert second.text == (
        "<div>You sit with a customer until its forecast is one it trusts.</div>"
    )


def test_a_posting_that_is_only_lists_has_them_as_its_text() -> None:
    answer: Any = usual()
    answer[0]["description"] = ""
    answer[0]["additional"] = "  "
    del answer[0]["lists"][0]
    assert read(answer=answer)[0].text == (
        "<h3>Skills &amp; habits</h3>\n"
        "<ul><li>Three years with a warehouse</li><li>Tests before a release</li></ul>"
    )


def test_a_posting_with_no_text_at_all_refuses_the_answer() -> None:
    """Lever lets a company publish one; the domain has no posting without a text,
    and nothing is dropped without a word (ADR-0020).
    """
    answer: Any = usual()
    answer[1] |= {"description": "", "lists": [], "additional": ""}
    with pytest.raises(UnexpectedAnswerError) as raised:
        read(answer=answer)
    assert raised.value.reason == (
        "posting 2 (id c93a7e54-18b2-4f06-a5d7-90e1b2c3d4f5): "
        "text: String should match pattern '\\S'"
    )


@pytest.mark.parametrize(
    argnames="categories",
    argvalues=[None, {}, {"team": "Research"}, {"location": ""}, {"location": None}],
    ids=["null", "nothing in it", "no place among them", "an empty place", "a null"],
)
def test_a_place_the_source_leaves_out_is_none(categories: Any) -> None:
    answer: Any = usual()
    answer[0]["categories"] = categories
    first, second = read(answer=answer)
    assert first.place is None
    assert second.place == "Berlin, Germany"


def test_a_posting_without_its_categories_or_its_date_is_still_one() -> None:
    answer: Any = usual()
    del answer[0]["categories"]
    del answer[0]["createdAt"]
    del answer[0]["lists"]
    first = read(answer=answer)[0]
    assert first.place is None
    assert first.published_at is None
    assert first.title == "Data Engineer"


@pytest.mark.parametrize(
    argnames=("key", "value", "said"),
    argvalues=[
        ("createdAt", "yesterday", "createdAt: Input should be a valid datetime"),
        ("id", 7, "id: Input should be a valid string"),
        ("lists", [{"text": 7}], "lists.0.text: Input should be a valid string"),
        ("lists", "none", "lists: Input should be a valid tuple"),
        ("description", None, "description: Input should be a valid string"),
    ],
    ids=[
        "a date that is not one",
        "an identifier that is not text",
        "a list whose title is a number",
        "lists that are not a list",
        "a description that is null",
    ],
)
def test_a_key_in_another_shape_refuses_the_answer(
    key: str, value: Any, said: str
) -> None:
    answer: Any = usual()
    answer[1][key] = value
    with pytest.raises(UnexpectedAnswerError) as raised:
        read(answer=answer)
    assert raised.value.reason.startswith("posting 2")
    assert said in raised.value.reason


# the two instances of Lever


@pytest.mark.parametrize(
    argnames=("settings", "address"),
    argvalues=[
        (
            {"site": "globex-analytics-example"},
            "https://api.lever.co/v0/postings/globex-analytics-example?mode=json",
        ),
        (
            {"site": "globex-analytics-example", "instance": "global"},
            "https://api.lever.co/v0/postings/globex-analytics-example?mode=json",
        ),
        (
            {"site": "globex-analytics-example", "instance": "eu"},
            "https://api.eu.lever.co/v0/postings/globex-analytics-example?mode=json",
        ),
    ],
    ids=["no instance", "the global one", "the European one"],
)
def test_a_company_hosted_in_europe_is_asked_at_the_european_address(
    settings: dict[str, str], address: str
) -> None:
    connector, script, _ = a_connector(
        "lever", Reply(body=recorded(connector="lever", case="usual"))
    )
    company: Company = Company(
        name="Globex Analytics", connector="lever", settings=settings
    )
    assert len(connector.postings(company=company)) == 2
    assert [str(request.url) for request in script.requests] == [address]


def test_an_instance_lever_does_not_have_is_refused_before_it_is_asked() -> None:
    connector, script, _ = a_connector("lever", Reply())
    company: Company = Company(
        name="Globex Analytics",
        connector="lever",
        settings={"site": "globex-analytics-example", "instance": "us"},
    )
    with pytest.raises(UnknownCompanyError) as raised:
        connector.postings(company=company)
    assert raised.value.reason == (
        "its settings are not those of the connector: "
        "instance: Input should be 'global' or 'eu'"
    )
    assert script.requests == []
