"""Greenhouse: the job board of a company, read through its Job Board API.

    GET https://boards-api.greenhouse.io/v1/boards/<board>/jobs?content=true

The address is documented (https://docs.greenhouse.io/job-board.html) and asks
for no key. `content=true` adds the description of each posting to the list, so one
request gives everything a posting needs. The answer is an object, with the postings
under `jobs`; a board the source does not know is a 404.
"""

from collections.abc import Sequence
import html
from typing import ClassVar
from urllib.parse import quote

from pydantic import AwareDatetime, JsonValue

from hustleops.adapters.sources.connector import Connector
from hustleops.adapters.sources.reading import Reading, Shown, written
from hustleops.domain.posting import Posting
from hustleops.domain.value import Name, Value
from hustleops.domain.watchlist import Company

API = "https://boards-api.greenhouse.io/v1/boards"


class GreenhouseSettings(Value):
    """What a company gives to be found at Greenhouse."""

    # the token of its job board: the last part of the address of the board,
    # `acme` in https://job-boards.greenhouse.io/acme
    board: Name


class Location(Shown):
    """Where a posting is, as one text."""

    name: str | None = None


class Job(Shown):
    """One posting of a board, as Greenhouse shows it."""

    id: int
    title: str
    absolute_url: str
    # the description, as HTML whose `<` and `&` are written as entities
    content: str
    location: Location | None = None
    # not in the documentation of the list, and in every answer that was read
    first_published: AwareDatetime | None = None
    updated_at: AwareDatetime | None = None


class Greenhouse(Connector):
    """The connector of the job boards Greenhouse hosts."""

    name: ClassVar[str] = "greenhouse"
    settings: ClassVar[type[Value]] = GreenhouseSettings

    def postings(self, *, company: Company) -> Sequence[Posting]:
        reading: Reading = self.reading(company=company)
        wanted: GreenhouseSettings = reading.settings(shape=GreenhouseSettings)
        body: JsonValue = reading.answer(
            url=f"{API}/{quote(string=wanted.board, safe='')}/jobs",
            params={"content": "true"},
        )
        postings: list[Posting] = []
        for position, raw in enumerate(reading.listed(body=body, key="jobs"), start=1):
            with reading.posting(position=position, raw=raw):
                job: Job = Job.model_validate(obj=raw)
                postings.append(
                    Posting(
                        source=self.name,
                        source_id=str(object=job.id),
                        company=company.name,
                        title=job.title,
                        place=written(
                            value=job.location.name if job.location else None
                        ),
                        url=job.absolute_url,
                        # the entities are how the source carries the markup, not
                        # what it wrote: they are read once
                        text=html.unescape(s=job.content),
                        published_at=job.first_published,
                        updated_at=job.updated_at,
                        raw=raw,
                    )
                )
        return reading.whole(postings=postings)
