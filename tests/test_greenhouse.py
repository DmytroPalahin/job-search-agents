"""The connector of Greenhouse: which key of its answer becomes which field.

The answers are invented, in the shape the Job Board API gives
(`tests/answers/greenhouse/`); what every connector owes the port is in
`tests/test_connectors.py`.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from typing import TYPE_CHECKING, Any

import pytest

from hustleops.adapters.sources.greenhouse import Greenhouse, GreenhouseSettings
from hustleops.domain.errors import UnexpectedAnswerError
from tests.fakes import Reply, a_connector, example_company, recorded

if TYPE_CHECKING:
    from collections.abc import Sequence

    from hustleops.domain.posting import Posting

NEW_YORK: timezone = timezone(offset=timedelta(hours=-5))


def read(*, answer: Any) -> Sequence[Posting]:
    """What the connector returns for the company of the example, on this answer."""
    connector, _, _ = a_connector(
        "greenhouse", Reply(body=json.dumps(obj=answer).encode())
    )
    return connector.postings(company=example_company(connector="greenhouse"))


def usual() -> Any:
    return json.loads(recorded(connector="greenhouse", case="usual"))


def test_the_connector_is_named_as_the_watchlist_names_it() -> None:
    assert Greenhouse.name == "greenhouse"
    assert Greenhouse.settings is GreenhouseSettings
    assert set(GreenhouseSettings.model_fields) == {"board"}


def test_a_posting_takes_its_fields_from_the_keys_of_greenhouse() -> None:
    first, second = read(answer=usual())
    assert first.source == "greenhouse"
    assert first.source_id == "4012001"
    assert first.company == "Acme Robotics"
    assert first.title == "Backend Engineer, Fleet Telemetry"
    assert first.place == "Lyon, France"
    assert first.url == (
        "https://job-boards.greenhouse.io/acme-robotics-example/jobs/4012001"
        "?gh_jid=4012001"
    )
    assert first.published_at == datetime(2026, 12, 1, 9, 30, tzinfo=NEW_YORK)
    assert first.updated_at == datetime(2026, 12, 10, 14, 0, tzinfo=NEW_YORK)
    assert second.source_id == "4012002"
    assert second.title == "Robotics Field Technician"
    assert second.place == "Remote - EU"
    # each date keeps the offset the source wrote
    assert second.published_at == datetime(
        2026, 11, 12, 4, 5, 6, tzinfo=timezone(offset=timedelta(hours=-4))
    )


def test_the_text_is_the_markup_the_source_wrote_its_entities_read_once() -> None:
    """Greenhouse carries the markup as entities; what was an entity in the text of
    the company is one still.
    """
    raw: str = usual()["jobs"][0]["content"]
    assert raw.startswith("&lt;div class=&quot;content-intro&quot;&gt;")
    assert "&amp;nbsp;&amp;amp;" in raw
    first, second = read(answer=usual())
    assert first.text == (
        '<div class="content-intro"><p>Acme Robotics builds robots that sort '
        "parcels.</p></div>"
        "<p>Robots report what they do. You build what listens&nbsp;&amp; keeps the "
        "fleet moving.</p>"
        "<ul><li>Python and PostgreSQL</li><li>A team of five, in Lyon</li></ul>"
        '<div class="content-conclusion"><p>We answer every application.</p></div>'
    )
    assert second.text.startswith("<p>You install our robots at a customer's warehouse")


@pytest.mark.parametrize(
    argnames="location",
    argvalues=[None, {}, {"name": None}, {"name": ""}, {"name": "  "}],
    ids=["null", "nothing in it", "a name that is null", "an empty name", "spaces"],
)
def test_a_place_the_source_leaves_empty_is_none(location: Any) -> None:
    answer: Any = usual()
    answer["jobs"][0]["location"] = location
    first, second = read(answer=answer)
    assert first.place is None
    assert second.place == "Remote - EU"


def test_a_posting_without_the_key_of_its_place_has_none() -> None:
    answer: Any = usual()
    del answer["jobs"][0]["location"]
    assert read(answer=answer)[0].place is None


def test_the_dates_are_none_when_the_source_gives_none() -> None:
    """`first_published` is not in the documentation of the list."""
    answer: Any = usual()
    del answer["jobs"][0]["first_published"]
    answer["jobs"][0]["updated_at"] = None
    first, second = read(answer=answer)
    assert first.published_at is None
    assert first.updated_at is None
    assert second.published_at is not None


@pytest.mark.parametrize(
    argnames=("key", "value", "said"),
    argvalues=[
        (
            "updated_at",
            "2026-12-10T14:00:00",
            "updated_at: this date does not say its time zone",
        ),
        (
            "first_published",
            "last week",
            "first_published: this is not a date with its time",
        ),
        ("id", "the first", "id: this is not a whole number"),
        ("content", None, "content: this is not a text"),
        ("content", "  ", "text: this text is empty"),
        ("location", "Lyon", "location: this is not an object"),
    ],
    ids=[
        "a date without an offset",
        "a date that is not one",
        "an identifier that is not a number",
        "no description",
        "a description with nothing in it",
        "a place that is not an object",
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


def test_the_total_the_source_announces_is_not_what_is_counted() -> None:
    """The postings of the answer are: `meta` is not read."""
    answer: Any = usual()
    answer["meta"] = {"total": 99}
    assert len(read(answer=answer)) == 2
    del answer["meta"]
    assert len(read(answer=answer)) == 2
