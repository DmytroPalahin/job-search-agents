"""SmartRecruiters: the postings of a company, read through its Posting API.

    GET https://api.smartrecruiters.com/v1/companies/<company>/postings?offset=0&limit=100
    GET https://api.smartrecruiters.com/v1/companies/<company>/postings/<id>

The addresses are documented (https://developers.smartrecruiters.com/docs/posting-api)
and ask for no key. The first lists the postings of a company, a hundred per page,
without their text; the second gives one posting whole. A company therefore costs one
request per page and one per posting, at every run (ADR-0029): `country` keeps a
large company to the postings of one country.

Two things are particular to this source. An identifier it does not know is answered
as a company without postings is, with an empty list: a name written wrong reads as
an empty board. And a posting may leave between the list and its own address: a 404
there is a posting that is gone, and it is left out as it is on the site.

The list says how many postings it holds. A count that changes from one page to the
next is a list that moved while it was read, and a posting may have slipped between
two pages: the answer is refused, and the next run reads the company again.
"""

from collections.abc import Mapping, Sequence
import html
from http import HTTPStatus
import re
from typing import TYPE_CHECKING, Annotated, ClassVar
from urllib.parse import quote

from pydantic import AfterValidator, AwareDatetime, JsonValue, StringConstraints
from pydantic_core import PydanticCustomError

from hustleops.adapters.sources.connector import Connector
from hustleops.adapters.sources.reading import (
    Pages,
    Reading,
    Shown,
    ShownInCamelCase,
    written,
)
from hustleops.domain.posting import Posting
from hustleops.domain.value import Name, Value
from hustleops.domain.watchlist import Company

if TYPE_CHECKING:
    from hustleops.adapters.http_client import Answer

API = "https://api.smartrecruiters.com/v1/companies"
# how many postings a page of the list holds: the most the source gives
LIMIT: int = 100
# the code of a country, as the source writes it: two small letters
CODE: re.Pattern[str] = re.compile(pattern=r"[a-z]{2}")


def country_code(value: str) -> str:
    """Refuse what is not the code of a country."""
    if not CODE.fullmatch(string=value):
        raise PydanticCustomError(
            "not_a_country", "a country is written as its code of two letters, as fr"
        )
    return value


class SmartRecruitersSettings(Value):
    """What a company gives to be found at SmartRecruiters."""

    # its identifier: the last part of the address of its career page,
    # `Acme` in https://careers.smartrecruiters.com/Acme
    company: Name
    # the code of a country, `fr`, to read the postings of that country only
    country: (
        Annotated[
            str,
            StringConstraints(strict=True, strip_whitespace=True, to_lower=True),
            AfterValidator(country_code),
        ]
        | None
    ) = None


class Listed(Shown):
    """One posting of the list: the connector reads its identifier."""

    id: str


class Location(ShownInCamelCase):
    """Where a posting is."""

    # the place as one text: not in the documentation, and in every answer that
    # was read
    full_location: str | None = None
    city: str | None = None
    region: str | None = None
    country: str | None = None


class Section(Shown):
    """One part of the text of a posting: a title, and the text as HTML."""

    title: str | None = None
    text: str | None = None


class Sections(ShownInCamelCase):
    """The parts of the text of a posting, by the names the source gives them."""

    company_description: Section | None = None
    job_description: Section | None = None
    qualifications: Section | None = None
    additional_information: Section | None = None


class JobAd(Shown):
    """The text of a posting."""

    sections: Sections


class Job(ShownInCamelCase):
    """One posting, as SmartRecruiters shows it at its own address."""

    id: str
    # the title
    name: str
    posting_url: str
    job_ad: JobAd
    location: Location | None = None
    released_date: AwareDatetime | None = None


def place_of(*, job: Job) -> str | None:
    """Where a posting is: the place as the source writes it in one text, or its
    city, its region and its country.
    """
    if job.location is None:
        return None
    parts: list[str] = [
        part
        for part in (
            written(value=job.location.city),
            written(value=job.location.region),
            written(value=(job.location.country or "").upper()),
        )
        if part
    ]
    return written(value=job.location.full_location) or ", ".join(parts) or None


def text_of(*, job: Job) -> str:
    """The text of a posting, in one piece: each part under its title, in the order
    its page shows them.
    """
    sections: Sections = job.job_ad.sections
    pieces: list[str] = []
    for section in (
        sections.company_description,
        sections.job_description,
        sections.qualifications,
        sections.additional_information,
    ):
        if section is None or not (section.text or "").strip():
            continue
        if (section.title or "").strip():
            pieces.append(f"<h3>{html.escape(s=section.title or '')}</h3>")
        pieces.append(section.text or "")
    return "\n".join(pieces)


class SmartRecruiters(Connector):
    """The connector of the companies that publish through SmartRecruiters."""

    name: ClassVar[str] = "smartrecruiters"
    settings: ClassVar[type[Value]] = SmartRecruitersSettings

    def postings(self, *, company: Company) -> Sequence[Posting]:
        reading: Reading = self.reading(company=company)
        wanted: SmartRecruitersSettings = reading.settings(
            shape=SmartRecruitersSettings
        )
        address: str = f"{API}/{quote(string=wanted.company, safe='')}/postings"
        postings: list[Posting] = []
        for position, listed in enumerate(
            self.listed(reading=reading, address=address, country=wanted.country),
            start=1,
        ):
            with reading.posting(position=position, raw=listed):
                known: str = Listed.model_validate(obj=listed).id
            answer: Answer = reading.ask(
                url=f"{address}/{quote(string=known, safe='')}"
            )
            if answer.status == HTTPStatus.NOT_FOUND:
                # it left the site between the list and this request
                continue
            raw: JsonValue = reading.as_json(answer=answer)
            if not isinstance(raw, dict):
                raise reading.unexpected(
                    reason=f"posting {position} (id {known}) is not an object"
                )
            with reading.posting(position=position, raw=raw):
                job: Job = Job.model_validate(obj=raw)
                if job.id != known:
                    raise reading.unexpected(
                        reason=(
                            f"posting {position} (id {known}): the source answered "
                            f"with another posting (id {job.id})"
                        )
                    )
                postings.append(
                    Posting(
                        source=self.name,
                        source_id=job.id,
                        company=company.name,
                        title=job.name,
                        place=place_of(job=job),
                        url=job.posting_url,
                        text=text_of(job=job),
                        published_at=job.released_date,
                        updated_at=None,
                        raw=raw,
                    )
                )
        return reading.whole(postings=postings)

    def listed(
        self, *, reading: Reading, address: str, country: str | None
    ) -> Sequence[Mapping[str, JsonValue]]:
        """Every posting of the list of a company, page after page, each as the
        list shows it: without its text.
        """
        pages: Pages = Pages(reading=reading)
        offset: int = 0
        # how many postings the first page said the list holds
        expected: int | None = None
        while True:
            params: dict[str, str] = {
                "offset": str(object=offset),
                "limit": str(object=LIMIT),
            }
            if country is not None:
                params["country"] = country
            body: JsonValue = reading.answer(url=address, params=params)
            page: Sequence[Mapping[str, JsonValue]] = reading.listed(
                body=body, key="content"
            )
            # the source says how many postings the list holds: the pages are read
            # until that many were
            total: JsonValue = (
                body.get("totalFound") if isinstance(body, dict) else None
            )
            if not isinstance(total, int) or isinstance(total, bool):
                raise reading.unexpected(reason="the answer has no `totalFound`")
            if expected is not None and total != expected:
                raise reading.unexpected(
                    reason=(
                        f"the list held {expected} postings, then {total}: it "
                        "changed while it was read"
                    )
                )
            expected = total
            pages.add(page=page, offset=offset)
            offset += len(page)
            if offset >= total:
                return pages.postings
            if not page:
                raise reading.unexpected(
                    reason=f"the list says it holds {total} postings and shows {offset}"
                )
