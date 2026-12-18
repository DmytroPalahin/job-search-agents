"""The port of the store: what collection asks of whatever keeps the postings.

A run reads the sources of the watchlist one after the other and hands each answer to
the store, which says what the answer changed: what is new, what changed, what went
missing, what came back. The run itself is kept, with these figures for each company
and the reason of each failure, so that the next run and a person can read what
happened.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from collections.abc import Sequence
    from datetime import datetime

    from hustleops.domain.errors import SourceError, StoreError
    from hustleops.domain.history import Figures, Kept, Streak
    from hustleops.domain.posting import Posting
    from hustleops.domain.watchlist import Company


@runtime_checkable
class Store(Protocol):
    """Where the postings and the runs are kept.

    Every moment is given by whoever calls, with its time zone: the store has no
    clock of its own, and a test decides what time it is. An adapter that cannot do
    what it is asked raises a StoreError, never the error of its driver.
    """

    def start_run(self, *, at: datetime) -> int:
        """Open a run that starts at this moment, and return its number."""
        ...

    def keep(
        self, *, run: int, company: Company, postings: Sequence[Posting], at: datetime
    ) -> Figures:
        """Keep one answer of a source: every posting it shows for a company, read at
        this moment by this run. Return what the answer changed.

        A posting is the same from one answer to the next when it has the same
        company, the same source (its connector and its settings) and the same
        identifier at that source.

        - one that was never kept is kept, with its content as version 1;
        - one whose content hash is the one of its last version is marked as seen;
        - one whose content hash changed gets a new version, and keeps the others;
        - one that was kept, is not marked as gone and is missing from the answer is
          marked as gone at this moment;
        - one that was marked as gone and is in the answer is no longer.

        The answer is kept whole or not at all. It must be the whole answer of the
        source: a part of it would mark the rest as gone. The store refuses, with a
        ValueError and before anything is written, an answer that names an identifier
        twice or holds the posting of another company or source, and a moment without
        a time zone.
        """
        ...

    def keep_failure(
        self,
        *,
        run: int,
        company: Company,
        error: SourceError | StoreError,
        at: datetime,
    ) -> None:
        """Keep that this run has no postings for a company, and why: its source
        did not give them, or the store did not keep them. What is kept of its
        postings does not change: none of them is gone because of a failure.
        """
        ...

    def streak(self, *, company: Company) -> Streak | None:
        """Say for how long a company has not been read: the failures the runs kept
        for it since the last answer that was kept, and the moment of that answer.

        None when the last run that asked for the company kept its answer, and when
        no run ever asked for it.
        """
        ...

    def finish_run(self, *, run: int, at: datetime) -> None:
        """Close a run that ends at this moment."""
        ...

    def kept(self, *, company: Company) -> Sequence[Kept]:
        """Return every posting kept for a company and its source, with its history,
        in the order they were first kept: also those that are gone.
        """
        ...
