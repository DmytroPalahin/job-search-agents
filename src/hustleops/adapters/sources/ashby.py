"""Ashby: the job board of a company, read through its posting API.

    GET https://api.ashbyhq.com/posting-api/job-board/<board>

The address is documented (https://developers.ashbyhq.com/docs/public-job-posting-api)
and asks for no key. The answer is an object, with the postings under `jobs`; a board
the source does not know is a 404 whose body is not JSON. A posting marked as not
listed is one the company shows by its address only: it is left out, as it is on the
board.
"""

from collections.abc import Sequence
from typing import ClassVar
from urllib.parse import quote

from pydantic import AwareDatetime, JsonValue

from hustleops.adapters.sources.connector import Connector
from hustleops.adapters.sources.reading import Reading, ShownInCamelCase, written
from hustleops.domain.posting import Posting
from hustleops.domain.value import Name, Value
from hustleops.domain.watchlist import Company

API = "https://api.ashbyhq.com/posting-api/job-board"


class AshbySettings(Value):
    """What a company gives to be found at Ashby."""

    # the name of its job board: the last part of the address of the board,
    # `acme` in https://jobs.ashbyhq.com/acme
    board: Name


class Job(ShownInCamelCase):
    """One posting of a board, as Ashby shows it."""

    # not in the documentation, and in every answer that was read
    id: str | None = None
    title: str
    job_url: str
    description_html: str
    location: str | None = None
    is_listed: bool = True
    published_at: AwareDatetime | None = None


class Ashby(Connector):
    """The connector of the job boards Ashby hosts."""

    name: ClassVar[str] = "ashby"
    settings: ClassVar[type[Value]] = AshbySettings

    def postings(self, *, company: Company) -> Sequence[Posting]:
        reading: Reading = self.reading(company=company)
        wanted: AshbySettings = reading.settings(shape=AshbySettings)
        body: JsonValue = reading.answer(
            url=f"{API}/{quote(string=wanted.board, safe='')}"
        )
        postings: list[Posting] = []
        for position, raw in enumerate(reading.listed(body=body, key="jobs"), start=1):
            with reading.posting(position=position, raw=raw):
                job: Job = Job.model_validate(obj=raw)
                if not job.is_listed:
                    continue
                postings.append(
                    Posting(
                        source=self.name,
                        # a posting without an identifier is known by its address
                        source_id=job.id or job.job_url,
                        company=company.name,
                        title=job.title,
                        place=written(value=job.location),
                        url=job.job_url,
                        text=job.description_html,
                        published_at=job.published_at,
                        updated_at=None,
                        raw=raw,
                    )
                )
        return reading.whole(postings=postings)
