"""Collection: read each company of a watchlist at its source, and keep what it shows.

A run goes through the companies one after the other. A company whose source fails,
or whose answer the store cannot keep, does not stop the others (ADR-0026): the
failure is kept with its reason in place of the postings, and the run goes on. What
the run did with each company is returned, for whoever prints it.
"""

from collections.abc import Callable, Mapping, Sequence
from contextlib import suppress
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Literal

from pydantic import AwareDatetime, PositiveInt

from hustleops.domain.errors import SourceError, StoreError
from hustleops.domain.history import Figures, Streak
from hustleops.domain.value import Name, Text, Value
from hustleops.domain.watchlist import Company
from hustleops.ports.source import Source
from hustleops.ports.store import Store

if TYPE_CHECKING:
    from hustleops.domain.posting import Posting

# a board that loses this many postings in one answer, and half of what it showed,
# is said in the summary: a source that changed may look like this
MANY_GONE = 5


class Outcome(Value):
    """What a run did with one company: its postings were read and kept, or not."""

    company: Company
    # what its answer changed, when it was read and kept
    figures: Figures | None = None
    # otherwise who failed: the source, which did not give the postings, or the
    # store, which did not keep them
    failed: Literal["source", "store"] | None = None
    # the error, by its name, and what it says
    error: Name | None = None
    reason: Text | None = None
    # for how long the company has not been read, as the store remembers it
    streak: Streak | None = None

    @property
    def shrank(self) -> bool:
        """Whether the answer took away many postings at once: at least five, and
        half or more of those the source showed before.

        The postings are kept and marked as gone all the same: a board does close.
        A person is told, since a source read in part would look the same.
        """
        if self.figures is None:
            return False
        return (
            self.figures.gone >= MANY_GONE
            and 2 * self.figures.gone >= self.figures.shown_before
        )


class Collected(Value):
    """One run of collection: its number in the store, and what it did with each
    company, in the order of the watchlist.
    """

    run: PositiveInt
    started_at: AwareDatetime
    outcomes: tuple[Outcome, ...]
    # why the store did not close the run, when it did not
    not_closed: Text | None = None

    @property
    def unread(self) -> tuple[Outcome, ...]:
        """The companies whose postings were not read, or not kept."""
        return tuple(outcome for outcome in self.outcomes if outcome.failed)

    @property
    def store_failed(self) -> bool:
        """Whether the store refused something during the run."""
        return self.not_closed is not None or any(
            outcome.failed == "store" for outcome in self.outcomes
        )


def utc_now() -> datetime:
    """The moment it is, with its time zone."""
    return datetime.now(tz=UTC)


def collect(
    *,
    companies: Sequence[Company],
    sources: Mapping[str, Source],
    store: Store,
    now: Callable[[], datetime] = utc_now,
) -> Collected:
    """Read each company at the source its connector names, and keep its postings.

    `sources` holds a source for the connector of every company. A StoreError is
    raised only when the run cannot be opened: from then on, a failure is one line
    of the result.
    """
    started_at: datetime = now()
    run: int = store.start_run(at=started_at)
    outcomes: list[Outcome] = [
        read(
            company=company,
            source=sources[company.connector],
            store=store,
            run=run,
            now=now,
        )
        for company in companies
    ]
    not_closed: str | None = None
    try:
        store.finish_run(run=run, at=now())
    except StoreError as error:
        not_closed = error.reason
    return Collected(
        run=run,
        started_at=started_at,
        outcomes=tuple(outcomes),
        not_closed=not_closed,
    )


def read(
    *,
    company: Company,
    source: Source,
    store: Store,
    run: int,
    now: Callable[[], datetime],
) -> Outcome:
    """Read one company and keep its postings, or keep why it was not done."""
    try:
        postings: Sequence[Posting] = source.postings(company=company)
    except SourceError as error:
        return unread(
            company=company, failed="source", error=error, store=store, run=run, now=now
        )
    try:
        figures: Figures = store.keep(
            run=run, company=company, postings=postings, at=now()
        )
    except StoreError as error:
        return unread(
            company=company, failed="store", error=error, store=store, run=run, now=now
        )
    return Outcome(company=company, figures=figures)


def unread(
    *,
    company: Company,
    failed: Literal["source", "store"],
    error: SourceError | StoreError,
    store: Store,
    run: int,
    now: Callable[[], datetime],
) -> Outcome:
    """Keep that a company was not read, and say for how long it has not been.

    A store that did not keep the postings may not keep the failure either: the
    outcome then says what failed, without the history the store would have given.
    """
    streak: Streak | None = None
    with suppress(StoreError):
        store.keep_failure(run=run, company=company, error=error, at=now())
        streak = store.streak(company=company)
    return Outcome(
        company=company,
        failed=failed,
        error=type(error).__name__,
        reason=error.reason,
        streak=streak,
    )
