"""The port of a source: what collection asks of a connector.

One connector reads one kind of source (the boards of an applicant tracking system, a
job board) for every company that publishes there. Collection knows none of them: it
knows this promise, and each step after it knows the posting the promise returns.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from collections.abc import Sequence

    from hustleops.domain.posting import Posting
    from hustleops.domain.watchlist import Company


@runtime_checkable
class Source(Protocol):
    """A kind of source, as its connector shows it: a name, and one question.

    The question is asked plainly, without `await` (ADR-0013): a run reads its sources
    one after the other.
    """

    @property
    def name(self) -> str:
        """The kind of source: what a company of the watchlist writes as its
        `connector`, and what each posting carries as its `source`.
        """
        ...

    def postings(self, *, company: Company) -> Sequence[Posting]:
        """Return every posting the source shows for this company, at this moment.

        The whole list and not only what is new: a posting that was there at the last
        run and is missing from this answer has disappeared. Deciding what is new or
        changed belongs to whoever calls, with the content hash of a posting.

        A connector that cannot answer raises an error of the domain, never the one of
        the library it speaks through: SourceRefusedError, SourceUnavailableError,
        UnexpectedAnswerError or UnknownCompanyError.
        """
        ...
