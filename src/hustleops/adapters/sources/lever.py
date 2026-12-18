"""Lever: the job site of a company, read through its Postings API.

    GET https://api.lever.co/v0/postings/<site>?mode=json
    GET https://api.eu.lever.co/v0/postings/<site>?mode=json    for a company hosted in Europe

The address is documented (https://github.com/lever/postings-api) and asks for no key.
The answer is a list of postings, the published ones only; a site the source does not
know is a 404. Lever keeps a posting in several pieces, an introduction, lists with
their titles and a closing text: they are put together in the order its own page
shows them.
"""

from collections.abc import Mapping, Sequence
import html
from typing import ClassVar, Literal
from urllib.parse import quote

from pydantic import AwareDatetime, JsonValue

from hustleops.adapters.sources.connector import Connector
from hustleops.adapters.sources.reading import (
    Reading,
    Shown,
    ShownInCamelCase,
    written,
)
from hustleops.domain.posting import Posting
from hustleops.domain.value import Name, Value
from hustleops.domain.watchlist import Company

# Lever hosts a company on one of two instances, each with its own address
API: Mapping[str, str] = {
    "global": "https://api.lever.co/v0/postings",
    "eu": "https://api.eu.lever.co/v0/postings",
}


class LeverSettings(Value):
    """What a company gives to be found at Lever."""

    # the name of its job site: the last part of the address of the site,
    # `acme` in https://jobs.lever.co/acme
    site: Name
    # where Lever hosts it: `eu` for a site at https://jobs.eu.lever.co
    instance: Literal["global", "eu"] = "global"


class Categories(Shown):
    """How a posting is sorted: the connector reads its place."""

    location: str | None = None


class Listed(Shown):
    """One list of a posting, such as its requirements: a title, and the items as
    HTML.
    """

    text: str = ""
    content: str = ""


class Job(ShownInCamelCase):
    """One posting of a site, as Lever shows it."""

    id: str
    # the title
    text: str
    hosted_url: str
    # the introduction and the body, as HTML
    description: str = ""
    lists: tuple[Listed, ...] = ()
    # the closing text, as HTML
    additional: str = ""
    categories: Categories | None = None
    # milliseconds since 1970, not in the documentation and in every answer that was
    # read
    created_at: AwareDatetime | None = None


def text_of(*, job: Job) -> str:
    """The text of a posting, in one piece: the description, each list under its
    title, then the closing text.
    """
    pieces: list[str] = [job.description]
    pieces.extend(
        f"<h3>{html.escape(s=item.text)}</h3>\n<ul>{item.content}</ul>"
        for item in job.lists
    )
    pieces.append(job.additional)
    return "\n".join(piece for piece in pieces if piece.strip())


class Lever(Connector):
    """The connector of the job sites Lever hosts."""

    name: ClassVar[str] = "lever"
    settings: ClassVar[type[Value]] = LeverSettings

    def postings(self, *, company: Company) -> Sequence[Posting]:
        reading: Reading = self.reading(company=company)
        wanted: LeverSettings = reading.settings(shape=LeverSettings)
        body: JsonValue = reading.answer(
            url=f"{API[wanted.instance]}/{quote(string=wanted.site, safe='')}",
            params={"mode": "json"},
        )
        postings: list[Posting] = []
        for position, raw in enumerate(reading.listed(body=body), start=1):
            with reading.posting(position=position, raw=raw):
                job: Job = Job.model_validate(obj=raw)
                postings.append(
                    Posting(
                        source=self.name,
                        source_id=job.id,
                        company=company.name,
                        title=job.text,
                        place=written(
                            value=job.categories.location if job.categories else None
                        ),
                        url=job.hosted_url,
                        text=text_of(job=job),
                        published_at=job.created_at,
                        updated_at=None,
                        raw=raw,
                    )
                )
        return reading.whole(postings=postings)
