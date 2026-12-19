"""Recruitee: the career site of a company, read through its Careers Site API.

    GET https://<site>/api/offers/

The address is documented (https://docs.recruitee.com/reference/offers) and is on the
career site of the company, so the `robots.txt` of that site is read first (ADR-0027).
One request returns every published offer with its text, under `offers`; a site the
source does not host is a 404.

It asks for no key until 10 February 2027. From that day the source wants, in every
call, a token that only the company can make
(https://docs.recruitee.com/reference/authentication-1), and answers 401 without it:
a run then reports the company as refused, and this connector is to be read another
way or removed (ADR-0030).
"""

from collections.abc import Sequence
from typing import Annotated, ClassVar

from pydantic import AwareDatetime, BeforeValidator, JsonValue

from hustleops.adapters.sources.connector import Connector
from hustleops.adapters.sources.reading import (
    Host,
    Reading,
    Shown,
    places,
    town,
    written,
)
from hustleops.domain.posting import Posting
from hustleops.domain.value import Value
from hustleops.domain.watchlist import Company

# how Recruitee ends a date: `2026-12-01 09:30:00 UTC`
UTC_WRITTEN = " UTC"


class RecruiteeSettings(Value):
    """What a company gives to be found at Recruitee."""

    # the host of its career site, as the address of the site shows it:
    # `acme.recruitee.com`, or the domain of the company, `careers.acme.example`
    site: Host


def with_an_offset(value: object) -> object:
    """A date of Recruitee, with its time zone written as a date of the web writes
    it: `2026-12-01 09:30:00 UTC` becomes `2026-12-01 09:30:00+00:00`.

    Anything else is left for pydantic to read, or to refuse.
    """
    if isinstance(value, str) and value.endswith(UTC_WRITTEN):
        return f"{value.removesuffix(UTC_WRITTEN)}+00:00"
    return value


Moment = Annotated[AwareDatetime, BeforeValidator(with_an_offset)]


class Location(Shown):
    """One place of an offer."""

    city: str | None = None
    country: str | None = None
    # what the company calls the place, when it names neither a city nor a country
    name: str | None = None


class Offer(Shown):
    """One offer of a career site, as Recruitee shows it."""

    id: int
    title: str
    careers_url: str
    # the two parts of the text, each as HTML
    description: str | None = None
    requirements: str | None = None
    locations: tuple[Location, ...] = ()
    # the place written on the offer itself: in the documentation of one offer, and
    # in every list that was read
    city: str | None = None
    country: str | None = None
    location: str | None = None
    published_at: Moment | None = None
    updated_at: Moment | None = None


def place_of(*, offer: Offer) -> str | None:
    """Where an offer is: each of its places, then the place written on the offer
    itself, then nothing.
    """
    listed: str | None = places(
        each=(
            town(city=location.city, country=location.country)
            or written(value=location.name)
            for location in offer.locations
        )
    )
    return (
        listed
        or town(city=offer.city, country=offer.country)
        or written(value=offer.location)
    )


def text_of(*, offer: Offer) -> str:
    """The text of an offer, in one piece: its description, then its requirements."""
    pieces: tuple[str | None, ...] = (offer.description, offer.requirements)
    return "\n".join(piece for piece in pieces if piece and piece.strip())


class Recruitee(Connector):
    """The connector of the career sites Recruitee hosts."""

    name: ClassVar[str] = "recruitee"
    settings: ClassVar[type[Value]] = RecruiteeSettings
    on_a_site: ClassVar[bool] = True

    def postings(self, *, company: Company) -> Sequence[Posting]:
        reading: Reading = self.reading(company=company)
        wanted: RecruiteeSettings = reading.settings(shape=RecruiteeSettings)
        body: JsonValue = reading.answer(url=f"https://{wanted.site}/api/offers/")
        postings: list[Posting] = []
        for position, raw in enumerate(
            reading.listed(body=body, key="offers"), start=1
        ):
            with reading.posting(position=position, raw=raw):
                offer: Offer = Offer.model_validate(obj=raw)
                postings.append(
                    Posting(
                        source=self.name,
                        source_id=str(object=offer.id),
                        company=company.name,
                        title=offer.title,
                        place=place_of(offer=offer),
                        url=offer.careers_url,
                        text=text_of(offer=offer),
                        published_at=offer.published_at,
                        updated_at=offer.updated_at,
                        raw=raw,
                    )
                )
        return reading.whole(postings=postings)
