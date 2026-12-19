"""One reading of a source: what the connectors share once they know what to ask.

Everything that can go wrong between a company of the watchlist and its postings ends
here as an error of the domain, which names the source and the company: settings that
are not those of the connector, a source that does not answer or that refuses, a site
whose `robots.txt` forbids the address, an answer in another shape. A connector keeps
what is particular to its source: the address, where the postings are in the answer,
and which key becomes which field.

An answer is read strictly (ADR-0020): one posting that cannot be read refuses the
whole answer, so that no posting is lost without a word. So does an answer that names
an identifier twice: nobody can say which of the two is the posting.

A source may answer in several requests, its postings in pages or the text of each
posting at an address of its own (ADR-0029): the company is then read whole or not at
all, and what the pages share is here too.
"""

from collections.abc import Generator, Iterable, Mapping, Sequence
from contextlib import contextmanager
from http import HTTPStatus
import json
import re
from typing import TYPE_CHECKING, Annotated

from defusedxml import DefusedXmlException
from defusedxml.ElementTree import ParseError, fromstring
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    JsonValue,
    StringConstraints,
    ValidationError,
)
from pydantic.alias_generators import to_camel
from pydantic_core import PydanticCustomError

from hustleops.adapters.http_client import (
    Answer,
    AskedTooOftenError,
    HttpClient,
    NoAnswerError,
    NotAllowedError,
)
from hustleops.domain.errors import (
    SourceRefusedError,
    SourceUnavailableError,
    UnexpectedAnswerError,
    UnknownCompanyError,
)
from hustleops.domain.posting import Posting
from hustleops.domain.value import Value
from hustleops.domain.watchlist import Company

if TYPE_CHECKING:
    from xml.etree.ElementTree import Element

# what an answer gets wrong, in the words of the project, under the name pydantic gives
# the mistake; any other refusal keeps the words of pydantic
REASONS: Mapping[str, str] = {
    "missing": "this key is missing",
    "string_type": "this is not a text",
    # the one pattern of the domain is that of a text with something to read in it
    "string_pattern_mismatch": "this text is empty",
    "string_too_short": "this text is empty",
    "int_type": "this is not a whole number",
    "int_parsing": "this is not a whole number",
    "int_from_float": "this is not a whole number",
    "bool_type": "this is neither true nor false",
    "bool_parsing": "this is neither true nor false",
    "dict_type": "this is not an object",
    "model_type": "this is not an object",
    "list_type": "this is not a list",
    "tuple_type": "this is not a list",
    "datetime_type": "this is not a date with its time",
    "datetime_parsing": "this is not a date with its time",
    "datetime_from_date_parsing": "this is not a date with its time",
    "timezone_aware": "this date does not say its time zone",
}
# how pydantic starts the sentence of a rule of the project, which says it all alone
A_RULE: str = "Value error, "
# the statuses by which a source says that it wants a login, or forbids
REFUSALS: frozenset[int] = frozenset({HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN})
# the name of a host, in small letters: labels of letters, digits and hyphens between
# dots, the last one starting with a letter, so that a number is not taken for a name
HOST: re.Pattern[str] = re.compile(
    pattern=(
        r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+"
        r"[a-z][a-z0-9-]{0,61}[a-z0-9]"
    )
)


def host_name(value: str) -> str:
    """Refuse what is not the name of a host: an address, a path, a port, a number.

    A company that is read on its own site gives the host of that site, and the
    connector writes the address around it: nothing a watchlist holds can add a path,
    a login or a port to it.
    """
    if not HOST.fullmatch(string=value):
        raise PydanticCustomError(
            "not_a_host",
            "a site is named by its host alone, as careers.acme.example: no "
            "https://, no path and no port",
        )
    return value


# the host of the career site of a company, as the address of the site shows it:
# `careers.acme.example` in https://careers.acme.example/jobs
Host = Annotated[
    str,
    StringConstraints(strict=True, strip_whitespace=True, to_lower=True),
    AfterValidator(host_name),
]


class Shown(BaseModel):
    """What a connector reads of one posting: the keys it uses, under the names the
    source gives them.

    A key the source adds is ignored: sources add keys without notice. A key the
    connector reads and that is missing, or of another type, refuses the answer.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")


class ShownInCamelCase(Shown):
    """The same, for a source that writes `hostedUrl` where Python writes
    `hosted_url`: a field is read under the name the source gives it.
    """

    model_config = ConfigDict(alias_generator=to_camel)


def said(*, error: ValidationError) -> str:
    """What pydantic refused first, in one line: the key, and why, in the words of
    the project where it has some.
    """
    first = error.errors()[0]
    where: str = ".".join(str(object=key) for key in first["loc"])
    reason: str = REASONS.get(first["type"], first["msg"].removeprefix(A_RULE))
    more: int = error.error_count() - 1
    line: str = f"{where}: {reason}" if where else reason
    return f"{line} (and {more} more)" if more else line


def written(*, value: str | None) -> str | None:
    """What a source wrote, or None when it wrote nothing.

    An empty text, or a key left out, is how a source says that a posting names no
    place: both are the same to the domain.
    """
    return (value or "").strip() or None


def town(*, city: str | None, country: str | None) -> str | None:
    """A city and its country as one text, `Lyon, France`, or the one of the two the
    source wrote.
    """
    parts: list[str] = [
        part for part in (written(value=city), written(value=country)) if part
    ]
    return ", ".join(parts) or None


def places(*, each: Iterable[str | None]) -> str | None:
    """Several places as one text, `Lyon, France; Ghent, Belgium`: each one once, in
    the order of the source. Two offices in one city are one place to live in.
    """
    named: list[str] = []
    for place in each:
        if place and place not in named:
            named.append(place)
    return "; ".join(named) or None


class Reading:
    """One question to a source: which source, for which company, through which
    client, and whether the source is read on the site of the company.

    The question may take several requests: each is asked with `ask`, or with
    `answer` and `feed`, which also read what came back.
    """

    def __init__(
        self,
        *,
        source: str,
        company: Company,
        client: HttpClient,
        on_a_site: bool = False,
    ) -> None:
        self.source: str = source
        self.company: Company = company
        self.client: HttpClient = client
        self.on_a_site: bool = on_a_site

    def settings[Wanted: Value](self, *, shape: type[Wanted]) -> Wanted:
        """The settings of the company, as the connector needs them.

        The watchlist is checked when it is read; a company built in code can still
        carry the settings of another connector, and the source is then not asked.
        """
        try:
            return shape.model_validate(obj=self.company.settings)
        except ValidationError as error:
            raise UnknownCompanyError(
                source=self.source,
                company=self.company.name,
                reason=f"its settings are not those of the connector: {said(error=error)}",
            ) from error

    def ask(self, *, url: str, params: Mapping[str, str] | None = None) -> Answer:
        """Ask an address of the source, and return what it answered, whatever the
        status: a connector that gives a status a meaning of its own reads it here.
        """
        try:
            return self.client.get(url=url, params=params, on_a_site=self.on_a_site)
        except (AskedTooOftenError, NotAllowedError) as error:
            raise SourceRefusedError(
                source=self.source, company=self.company.name, reason=error.reason
            ) from error
        except NoAnswerError as error:
            raise SourceUnavailableError(
                source=self.source, company=self.company.name, reason=error.reason
            ) from error

    def given(self, *, answer: Answer) -> bytes:
        """The body of an answer that gave what was asked for, and the error of the
        domain for any other: what each status means at every source.
        """
        if answer.status == HTTPStatus.NOT_FOUND:
            raise UnknownCompanyError(
                source=self.source,
                company=self.company.name,
                reason="the source has no company under these settings (404)",
            )
        if answer.status in REFUSALS:
            raise SourceRefusedError(
                source=self.source,
                company=self.company.name,
                reason=f"the source asks for a login or forbids ({answer.status})",
            )
        if answer.status != HTTPStatus.OK:
            raise self.unexpected(reason=f"the source answered {answer.status}")
        return answer.body

    def as_json(self, *, answer: Answer) -> JsonValue:
        """What a source answered, read as JSON."""
        body: bytes = self.given(answer=answer)
        try:
            return json.loads(body)
        except ValueError as error:
            raise self.unexpected(reason="the answer is not JSON") from error

    def answer(self, *, url: str, params: Mapping[str, str] | None = None) -> JsonValue:
        """Ask an address of the source, and return its answer read as JSON."""
        return self.as_json(answer=self.ask(url=url, params=params))

    def feed(self, *, url: str, params: Mapping[str, str] | None = None) -> "Element":
        """Ask an address of the source, and return its answer read as XML.

        The answer is text nobody of the project wrote: a document type or an entity
        of its own, which is how such a text makes a reader fetch a file or fill the
        memory, refuses it.
        """
        body: bytes = self.given(answer=self.ask(url=url, params=params))
        try:
            return fromstring(body, forbid_dtd=True)
        except ParseError as error:
            raise self.unexpected(reason="the answer is not XML") from error
        except DefusedXmlException as error:
            raise self.unexpected(
                reason="the answer is XML with a document type or entities of its own"
            ) from error

    def listed(
        self, *, body: JsonValue, key: str | None = None
    ) -> Sequence[Mapping[str, JsonValue]]:
        """The postings of an answer, each as the source wrote it.

        They are the list under a key of the answer, or the answer itself for a source
        that answers with a list.
        """
        found: JsonValue = body
        if key is not None:
            if not isinstance(body, dict) or key not in body:
                raise self.unexpected(reason=f"the answer has no `{key}`")
            found = body[key]
        if not isinstance(found, list):
            raise self.unexpected(reason="the postings are not a list")
        postings: list[Mapping[str, JsonValue]] = []
        for position, item in enumerate(found, start=1):
            if not isinstance(item, dict):
                raise self.unexpected(reason=f"posting {position} is not an object")
            postings.append(item)
        return postings

    @contextmanager
    def posting(
        self, *, position: int, raw: Mapping[str, JsonValue], identifier: str = "id"
    ) -> Generator[None, None, None]:
        """Read one posting of an answer: what pydantic refuses inside this block
        refuses the answer, and says which posting and which key.

        The posting is named by its position in the answer, counted from 1, and by
        the identifier the source gives it, when it gives one: under `id`, or under
        the key the connector names.
        """
        try:
            yield
        except ValidationError as error:
            known: JsonValue = raw.get(identifier)
            which: str = (
                f"posting {position} (id {known})"
                if isinstance(known, (str, int)) and not isinstance(known, bool)
                else f"posting {position}"
            )
            raise self.unexpected(reason=f"{which}: {said(error=error)}") from error

    def whole(self, *, postings: Sequence[Posting]) -> Sequence[Posting]:
        """The postings of an answer, once each of them has an identifier of its own.

        A posting is known from one run to the next by its identifier at the source:
        an answer that gives one to two postings is refused, and says which ones.
        """
        first: dict[str, int] = {}
        for position, posting in enumerate(postings, start=1):
            if posting.source_id in first:
                raise self.unexpected(
                    reason=(
                        f"postings {first[posting.source_id]} and {position} have "
                        f"the same identifier ({posting.source_id})"
                    )
                )
            first[posting.source_id] = position
        return postings

    def unexpected(self, *, reason: str) -> UnexpectedAnswerError:
        """The error of an answer the connector does not read."""
        return UnexpectedAnswerError(
            source=self.source, company=self.company.name, reason=reason
        )


class Pages:
    """The postings of a source that shows them in pages, as the pages are read.

    A list moves while it is read: a posting published in between pushes every other
    one place down, and the last of a page comes back as the first of the next. A
    posting shown again exactly as it was is that posting, and is kept once; one
    shown again in other words is left for `Reading.whole` to refuse.
    """

    def __init__(self, *, reading: Reading) -> None:
        self.reading: Reading = reading
        # the postings read so far, each as the source wrote it, in its order
        self.postings: list[Mapping[str, JsonValue]] = []
        self._seen: set[str] = set()

    def add(self, *, page: Sequence[Mapping[str, JsonValue]], offset: int) -> None:
        """Add a page, which starts at this offset of the list.

        A page that holds postings and none the pages before it did not hold is a
        source that answers every page with the same one: the reading would never
        end, so the answer is refused there.
        """
        new: int = 0
        for posting in page:
            shown: str = json.dumps(obj=posting, sort_keys=True)
            if shown not in self._seen:
                self._seen.add(shown)
                self.postings.append(posting)
                new += 1
        if page and not new:
            raise self.reading.unexpected(
                reason=(
                    f"the page at offset {offset} shows nothing the pages before "
                    "it did not: the source does not turn its pages"
                )
            )
