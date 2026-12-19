"""Teamtailor: the career site of a company, read through its RSS feed.

    GET https://<site>/jobs.rss?offset=0&per_page=100

The API of Teamtailor asks for a key of the company. Its career sites publish a feed
that asks for none, documented
(https://support.teamtailor.com/en/articles/11171756-rss-feed-how-to-guide): every
published job with its whole text, a hundred per page (ADR-0030). The feed is on the
career site of the company, so the `robots.txt` of that site is read first
(ADR-0027); a site the source does not host is a 404.

The feed is XML, and a posting is kept as JSON: an item becomes an object, each of
its elements under its name, `tt:locations` as the list of its places.
"""

from collections.abc import Mapping, Sequence
from email.utils import parsedate_to_datetime
from typing import TYPE_CHECKING, Annotated, ClassVar

from pydantic import AwareDatetime, BeforeValidator, Field, JsonValue
from pydantic_core import PydanticCustomError

from hustleops.adapters.sources.connector import Connector
from hustleops.adapters.sources.reading import (
    Host,
    Pages,
    Reading,
    Shown,
    places,
    town,
    written,
)
from hustleops.domain.posting import Posting
from hustleops.domain.value import Value
from hustleops.domain.watchlist import Company

if TYPE_CHECKING:
    from datetime import datetime
    from xml.etree.ElementTree import Element

# how many jobs a page of the feed holds: its default, written out
PER_PAGE: int = 100
# the namespace of the elements Teamtailor adds to RSS, and the prefix its feed
# gives them
NAMESPACE = "{https://teamtailor.com/locations}"
PREFIX = "tt:"
# the elements that hold several of the same thing, read as a list however many
# there are
LISTS: frozenset[str] = frozenset({"tt:locations"})


class TeamtailorSettings(Value):
    """What a company gives to be found at Teamtailor."""

    # the host of its career site, as the address of the site shows it:
    # `acme.teamtailor.com`, or the domain of the company, `careers.acme.example`
    site: Host


def as_a_date(value: object) -> object:
    """A date of a feed, written as mail writes one: `Tue, 01 Dec 2026 09:30:00
    +0100`.

    Anything else is left for pydantic to read, or to refuse.
    """
    if not isinstance(value, str):
        return value
    try:
        date: datetime = parsedate_to_datetime(value)
    except ValueError as error:
        raise PydanticCustomError(
            "not_a_date_of_a_feed",
            "a date of a feed is written as Tue, 01 Dec 2026 09:30:00 +0100",
        ) from error
    return date


class Place(Shown):
    """One place of a job."""

    city: str | None = Field(default=None, alias="tt:city")
    country: str | None = Field(default=None, alias="tt:country")
    # what the company calls the place, when it names neither a city nor a country
    name: str | None = Field(default=None, alias="tt:name")


class Job(Shown):
    """One item of a feed, as Teamtailor shows it."""

    guid: str
    title: str
    link: str
    # the whole text, as HTML
    description: str
    # an element left empty is a place that says nothing
    locations: tuple[Place | None, ...] | None = Field(
        default=None, alias="tt:locations"
    )
    published_at: Annotated[AwareDatetime, BeforeValidator(as_a_date)] | None = Field(
        default=None, alias="pubDate"
    )


def name_of(*, tag: str) -> str:
    """The name of an element as the feed writes it: `tt:city`, where the reader of
    XML gives the namespace in full.
    """
    return (
        f"{PREFIX}{tag.removeprefix(NAMESPACE)}" if tag.startswith(NAMESPACE) else tag
    )


def as_json(*, element: "Element") -> JsonValue:
    """An element of the feed as JSON: its text when it holds no element, a list
    when it is one of those that hold several of the same thing, and otherwise an
    object, each element it holds under its name.
    """
    if len(element) == 0:
        return element.text
    if name_of(tag=element.tag) in LISTS:
        return [as_json(element=child) for child in element]
    held: dict[str, list[JsonValue]] = {}
    for child in element:
        held.setdefault(name_of(tag=child.tag), []).append(as_json(element=child))
    return {
        name: values[0] if len(values) == 1 else values for name, values in held.items()
    }


def place_of(*, job: Job) -> str | None:
    """Where a job is: each of its places as a city and its country, or as the name
    the company gives it.
    """
    return places(
        each=(
            town(city=place.city, country=place.country) or written(value=place.name)
            for place in job.locations or ()
            if place is not None
        )
    )


class Teamtailor(Connector):
    """The connector of the career sites Teamtailor hosts."""

    name: ClassVar[str] = "teamtailor"
    settings: ClassVar[type[Value]] = TeamtailorSettings
    on_a_site: ClassVar[bool] = True

    def postings(self, *, company: Company) -> Sequence[Posting]:
        reading: Reading = self.reading(company=company)
        wanted: TeamtailorSettings = reading.settings(shape=TeamtailorSettings)
        pages: Pages = Pages(reading=reading)
        offset: int = 0
        while True:
            page: Sequence[Mapping[str, JsonValue]] = self.page(
                reading=reading, site=wanted.site, offset=offset
            )
            pages.add(page=page, offset=offset)
            # a page that is not full is the last one
            if len(page) < PER_PAGE:
                break
            offset += PER_PAGE
        postings: list[Posting] = []
        for position, raw in enumerate(pages.postings, start=1):
            with reading.posting(position=position, raw=raw, identifier="guid"):
                job: Job = Job.model_validate(obj=raw)
                postings.append(
                    Posting(
                        source=self.name,
                        source_id=job.guid,
                        company=company.name,
                        title=job.title,
                        place=place_of(job=job),
                        url=job.link,
                        text=job.description,
                        published_at=job.published_at,
                        updated_at=None,
                        raw=raw,
                    )
                )
        return reading.whole(postings=postings)

    def page(
        self, *, reading: Reading, site: str, offset: int
    ) -> Sequence[Mapping[str, JsonValue]]:
        """One page of the feed of a site: its items, each as JSON."""
        feed: Element = reading.feed(
            url=f"https://{site}/jobs.rss",
            params={"offset": str(object=offset), "per_page": str(object=PER_PAGE)},
        )
        channel: Element | None = feed.find(path="channel")
        if feed.tag != "rss" or channel is None:
            raise reading.unexpected(reason="the answer is not a feed with a `channel`")
        items: list[Mapping[str, JsonValue]] = []
        for position, item in enumerate(channel.findall(path="item"), start=1):
            shown: JsonValue = as_json(element=item)
            if not isinstance(shown, dict):
                raise reading.unexpected(
                    reason=f"posting {offset + position} is not an object"
                )
            items.append(shown)
        return items
