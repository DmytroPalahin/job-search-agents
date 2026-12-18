"""What is kept of a posting once it was collected: its history.

A posting read today must be recognised tomorrow. The store keeps, for each posting,
when it was first and last seen, when it went missing, and every content it had: a
content that changes is a new version beside the old one, never in its place
(ADR-0024). The steps that call a model work on what is new or changed, and a person
can read what a company rewrote.
"""

from collections.abc import Sequence
from datetime import datetime

from pydantic import AwareDatetime, NonNegativeInt, PositiveInt

from hustleops.domain.posting import Posting
from hustleops.domain.value import Name, Value
from hustleops.domain.watchlist import Company


class Figures(Value):
    """What keeping one answer of a source changed: the figures of a run for one
    company.
    """

    # the postings of the answer
    read: NonNegativeInt
    # those that were never kept before
    new: NonNegativeInt
    # those kept before with another content: each got a new version
    changed: NonNegativeInt
    # those kept before, missing from this answer, and marked as gone by it
    gone: NonNegativeInt
    # those of the answer that were marked as gone, and are no longer
    back: NonNegativeInt

    @property
    def shown_before(self) -> int:
        """The postings the source showed before this answer: those of the answer
        that were already there, and those the answer no longer has.
        """
        return self.read - self.new - self.back + self.gone


class Version(Value):
    """One content of a posting, and how long it was the one the source showed."""

    # 1 for the content the posting was first seen with, then 2, 3
    number: PositiveInt
    # the posting as it was read the first time it had this content
    posting: Posting
    first_seen_at: AwareDatetime
    last_seen_at: AwareDatetime


class Kept(Value):
    """A posting as the store keeps it: the same posting from one run to the next."""

    # the identifier the source gives it: with the company and its source, what makes
    # it this posting and no other
    source_id: Name
    first_seen_at: AwareDatetime
    last_seen_at: AwareDatetime
    # when an answer of its source came without it; None while the source shows it,
    # and again once it is back
    gone_at: AwareDatetime | None = None
    # every content it had, the oldest first: there is always one
    versions: tuple[Version, ...]

    @property
    def current(self) -> Posting:
        """The posting as it was last read with a new content."""
        return self.versions[-1].posting


class Streak(Value):
    """For how long a company has not been read: what the runs remember of a source
    that fails again and again.
    """

    # the runs in a row that asked for the company and kept a failure in place of
    # its postings, up to the last one
    runs: PositiveInt
    # the moment of the last answer that was kept; None when there never was one
    last_read_at: AwareDatetime | None = None


def refuse_what_cannot_be_kept(
    *, company: Company, postings: Sequence[Posting], at: datetime
) -> None:
    """Refuse an answer the store would keep wrong, before anything is written.

    These are mistakes of the code that calls, not of a source: a moment without a
    time zone, an identifier that comes twice, the posting of another company.
    """
    aware(at=at)
    seen: set[str] = set()
    for posting in postings:
        if posting.company != company.name or posting.source != company.connector:
            raise ValueError(
                f"posting {posting.source_id} is one of {posting.company} at "
                f"{posting.source}, not of {company.name} at {company.connector}"
            )
        if posting.source_id in seen:
            raise ValueError(
                f"the answer names the identifier {posting.source_id} twice"
            )
        seen.add(posting.source_id)


def aware(*, at: datetime) -> None:
    """Refuse a moment that does not say its time zone."""
    if at.tzinfo is None or at.utcoffset() is None:
        raise ValueError("a moment given to the store says its time zone")
