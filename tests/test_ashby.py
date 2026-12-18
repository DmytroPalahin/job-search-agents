"""The connector of Ashby: which key of its answer becomes which field.

The answers are invented, in the shape the posting API gives (`tests/answers/ashby/`);
what every connector owes the port is in `tests/test_connectors.py`.
"""

from __future__ import annotations

from datetime import UTC, datetime
import json
from typing import TYPE_CHECKING, Any

import pytest

from hustleops.adapters.sources.ashby import Ashby, AshbySettings
from hustleops.domain.errors import UnexpectedAnswerError
from tests.fakes import Reply, a_connector, example_company, recorded

if TYPE_CHECKING:
    from collections.abc import Sequence

    from hustleops.domain.posting import Posting


def read(*, answer: Any) -> Sequence[Posting]:
    """What the connector returns for the company of the example, on this answer."""
    connector, _, _ = a_connector("ashby", Reply(body=json.dumps(obj=answer).encode()))
    return connector.postings(company=example_company(connector="ashby"))


def usual() -> Any:
    return json.loads(recorded(connector="ashby", case="usual"))


def test_the_connector_is_named_as_the_watchlist_names_it() -> None:
    assert Ashby.name == "ashby"
    assert Ashby.settings is AshbySettings
    assert set(AshbySettings.model_fields) == {"board"}


def test_a_posting_takes_its_fields_from_the_keys_of_ashby() -> None:
    first, second = read(answer=usual())
    assert first.source == "ashby"
    assert first.source_id == "1d4c8a70-52e3-4b96-a1f8-7c0e9d2b3a45"
    assert first.company == "Initech Cloud"
    assert first.title == "Site Reliability Engineer"
    assert first.place == "Remote - France"
    assert first.url == (
        "https://jobs.ashbyhq.com/initech-cloud-example/"
        "1d4c8a70-52e3-4b96-a1f8-7c0e9d2b3a45"
    )
    assert first.published_at == datetime(2026, 11, 20, 8, 15, 30, 123000, tzinfo=UTC)
    # Ashby says when a posting was published, and not when it last changed
    assert first.updated_at is None
    assert second.source_id == "8f2b6e19-c0d4-47a3-9e58-4b1a7d6c5f02"
    assert second.title == "Solutions Architect"
    assert second.place == "Amsterdam"


def test_the_text_is_the_markup_of_the_source_as_it_came() -> None:
    first, second = read(answer=usual())
    assert first.text == usual()["jobs"][0]["descriptionHtml"]
    assert first.text.startswith('<p style="min-height:1.5em">Initech Cloud rents')
    assert second.text == (
        "<p>You draw, with a customer, the servers it will need next year.</p>"
    )


def test_a_posting_that_is_not_listed_is_left_out_as_on_the_board() -> None:
    """The company shows it to whoever has its address, and to nobody else."""
    answer: Any = usual()
    answer["jobs"][0]["isListed"] = False
    postings: Sequence[Posting] = read(answer=answer)
    assert [posting.title for posting in postings] == ["Solutions Architect"]


def test_a_posting_that_does_not_say_whether_it_is_listed_is() -> None:
    answer: Any = usual()
    del answer["jobs"][0]["isListed"]
    assert len(read(answer=answer)) == 2


def test_a_posting_that_is_not_listed_is_still_read_and_refused_when_it_cannot_be() -> (
    None
):
    """An answer is in the shape the connector reads, or it is not: a posting that is
    left out does not hide that the shape changed.
    """
    answer: Any = usual()
    answer["jobs"][0]["isListed"] = False
    del answer["jobs"][0]["title"]
    with pytest.raises(UnexpectedAnswerError, match="posting 1"):
        read(answer=answer)


def test_a_posting_without_an_identifier_is_known_by_its_address() -> None:
    """The documentation of Ashby shows no `id`; every answer that was read has one."""
    answer: Any = usual()
    del answer["jobs"][0]["id"]
    first, second = read(answer=answer)
    assert first.source_id == first.url
    assert second.source_id == "8f2b6e19-c0d4-47a3-9e58-4b1a7d6c5f02"


@pytest.mark.parametrize(
    argnames="location", argvalues=[None, "", "   "], ids=["null", "empty", "spaces"]
)
def test_a_place_the_source_leaves_empty_is_none(location: Any) -> None:
    answer: Any = usual()
    answer["jobs"][0]["location"] = location
    first, second = read(answer=answer)
    assert first.place is None
    assert second.place == "Amsterdam"


def test_the_date_is_none_when_the_source_gives_none() -> None:
    answer: Any = usual()
    del answer["jobs"][0]["publishedAt"]
    assert read(answer=answer)[0].published_at is None


@pytest.mark.parametrize(
    argnames=("key", "value", "said"),
    argvalues=[
        (
            "publishedAt",
            "2026-12-08T13:00:00",
            "publishedAt: Input should have timezone info",
        ),
        ("isListed", "perhaps", "isListed: Input should be a valid boolean"),
        ("descriptionHtml", None, "descriptionHtml: Input should be a valid string"),
        ("descriptionHtml", "", "text: String should match pattern"),
        ("location", ["Amsterdam"], "location: Input should be a valid string"),
        ("id", 12, "id: Input should be a valid string"),
    ],
    ids=[
        "a date without an offset",
        "a listing that is not yes or no",
        "no description",
        "a description with nothing in it",
        "a place that is a list",
        "an identifier that is a number",
    ],
)
def test_a_key_in_another_shape_refuses_the_answer(
    key: str, value: Any, said: str
) -> None:
    answer: Any = usual()
    answer["jobs"][1][key] = value
    with pytest.raises(UnexpectedAnswerError) as raised:
        read(answer=answer)
    assert raised.value.reason.startswith("posting 2")
    assert said in raised.value.reason


def test_the_version_the_source_announces_is_not_read() -> None:
    answer: Any = usual()
    del answer["apiVersion"]
    assert len(read(answer=answer)) == 2
