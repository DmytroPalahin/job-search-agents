"""One reading of a source: what the connectors share once they know what to ask.

Everything that can go wrong between a company of the watchlist and its postings ends
here as an error of the domain, which names the source and the company: settings that
are not those of the connector, a source that does not answer or that refuses, a site
whose `robots.txt` forbids the address, an answer in another shape. A connector keeps what is particular to its source: the
address, where the postings are in the answer, and which key becomes which field.

An answer is read strictly (ADR-0020): one posting that cannot be read refuses the
whole answer, so that no posting is lost without a word. So does an answer that names
an identifier twice: nobody can say which of the two is the posting.
"""

from collections.abc import Generator, Mapping, Sequence
from contextlib import contextmanager
from http import HTTPStatus

from pydantic import BaseModel, ConfigDict, JsonValue, ValidationError
from pydantic.alias_generators import to_camel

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

# the mistake an answer makes most, in the words of the project; any other refusal
# keeps the words of pydantic
REASONS: Mapping[str, str] = {"missing": "this key is missing"}
# the statuses by which a source says that it wants a login, or forbids
REFUSALS: frozenset[int] = frozenset({HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN})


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
    """What pydantic refused first, in one line: the key, and why."""
    first = error.errors()[0]
    where: str = ".".join(str(object=key) for key in first["loc"])
    reason: str = REASONS.get(first["type"], first["msg"])
    more: int = error.error_count() - 1
    line: str = f"{where}: {reason}" if where else reason
    return f"{line} (and {more} more)" if more else line


def written(*, value: str | None) -> str | None:
    """What a source wrote, or None when it wrote nothing.

    An empty text, or a key left out, is how a source says that a posting names no
    place: both are the same to the domain.
    """
    return (value or "").strip() or None


class Reading:
    """One question to a source: which source, for which company, through which
    client, and whether the source is read on the site of the company.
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

    def answer(self, *, url: str, params: Mapping[str, str] | None = None) -> JsonValue:
        """Ask an address of the source, and return its answer read as JSON."""
        try:
            answer: Answer = self.client.get(
                url=url, params=params, on_a_site=self.on_a_site
            )
        except (AskedTooOftenError, NotAllowedError) as error:
            raise SourceRefusedError(
                source=self.source, company=self.company.name, reason=error.reason
            ) from error
        except NoAnswerError as error:
            raise SourceUnavailableError(
                source=self.source, company=self.company.name, reason=error.reason
            ) from error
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
        try:
            return answer.as_json()
        except ValueError as error:
            raise self.unexpected(reason="the answer is not JSON") from error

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
        self, *, position: int, raw: Mapping[str, JsonValue]
    ) -> Generator[None, None, None]:
        """Read one posting of an answer: what pydantic refuses inside this block
        refuses the answer, and says which posting and which key.

        The posting is named by its position in the answer, counted from 1, and by
        the identifier the source gives it, when it gives one.
        """
        try:
            yield
        except ValidationError as error:
            known: JsonValue = raw.get("id")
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
