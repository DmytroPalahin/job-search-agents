"""The store on PostgreSQL: the postings, their history and the runs, in plain SQL.

One answer of a source is kept in one transaction: every posting of it, or none. The
row of the source is locked for that time, so that two runs that read the same company
at the same moment keep its answers one after the other.
"""

from collections.abc import Sequence
from datetime import datetime
from types import TracebackType
from typing import Any, LiteralString, NamedTuple, Self

import psycopg
from psycopg.types.json import Jsonb

from hustleops.adapters.postgres.connection import Connection, connect
from hustleops.adapters.postgres.schema import check, said
from hustleops.domain.errors import SourceError, StoreError
from hustleops.domain.history import (
    Figures,
    Kept,
    Streak,
    Version,
    aware,
    refuse_what_cannot_be_kept,
)
from hustleops.domain.posting import Posting
from hustleops.domain.watchlist import Company


class Last(NamedTuple):
    """What is kept of a posting when an answer arrives: its last version."""

    posting: int
    gone: bool
    version: int
    number: int
    content_hash: str


class PostgresStore:
    """The store of the postings and of the runs, in a PostgreSQL database."""

    def __init__(self, *, connection: Connection) -> None:
        self.connection: Connection = connection

    @classmethod
    def open(cls, *, url: str) -> Self:
        """Connect to the database at this address, and check that its schema is the
        one of this version of the package.

        Raises StoreUnavailableError for a database that cannot be reached,
        SchemaBehindError for one whose migrations are waiting, SchemaDiffersError
        for one this version of the package did not make.
        """
        connection: Connection = connect(url=url)
        try:
            check(connection=connection)
        except StoreError:
            connection.close()
            raise
        return cls(connection=connection)

    def close(self) -> None:
        """Close the connection."""
        self.connection.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def start_run(self, *, at: datetime) -> int:
        aware(at=at)
        try:
            return self._one(
                "INSERT INTO run (started_at) VALUES (%s) RETURNING id", (at,)
            )
        except psycopg.Error as error:
            raise StoreError(
                reason=f"the run was not opened: {said(error=error)}"
            ) from error

    def finish_run(self, *, run: int, at: datetime) -> None:
        aware(at=at)
        try:
            closed: int = self.connection.execute(
                "UPDATE run SET finished_at = %s WHERE id = %s", (at, run)
            ).rowcount
        except psycopg.Error as error:
            raise StoreError(
                reason=f"run {run} was not closed: {said(error=error)}"
            ) from error
        if not closed:
            raise StoreError(reason=f"run {run} was not closed: there is no such run")

    def keep(
        self, *, run: int, company: Company, postings: Sequence[Posting], at: datetime
    ) -> Figures:
        refuse_what_cannot_be_kept(company=company, postings=postings, at=at)
        try:
            with self.connection.transaction():
                source: int = self._source(company=company, at=at)
                figures: Figures = self._keep(
                    run=run, source=source, postings=postings, at=at
                )
                self.connection.execute(
                    """
                    INSERT INTO run_source
                        (run_id, source_id, at, read, new, changed, gone, back)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        run,
                        source,
                        at,
                        figures.read,
                        figures.new,
                        figures.changed,
                        figures.gone,
                        figures.back,
                    ),
                )
        except psycopg.Error as error:
            raise StoreError(
                reason=(
                    f"the postings of {company.name} were not kept: {said(error=error)}"
                )
            ) from error
        return figures

    def keep_failure(
        self,
        *,
        run: int,
        company: Company,
        error: SourceError | StoreError,
        at: datetime,
    ) -> None:
        aware(at=at)
        try:
            with self.connection.transaction():
                source: int = self._source(company=company, at=at)
                self.connection.execute(
                    """
                    INSERT INTO run_source (run_id, source_id, at, error, reason)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (run, source, at, type(error).__name__, error.reason),
                )
        except psycopg.Error as refused:
            raise StoreError(
                reason=(
                    f"the failure of {company.name} was not kept: {said(error=refused)}"
                )
            ) from refused

    def streak(self, *, company: Company) -> Streak | None:
        try:
            rows: list[tuple[Any, ...]] = self.connection.execute(
                """
                SELECT
                    (
                        SELECT count(*) FROM run_source AS failed
                        WHERE failed.source_id = source.id
                            AND failed.error IS NOT NULL
                            AND failed.run_id > coalesce(answered.run_id, 0)
                    ),
                    answered.at
                FROM company
                JOIN source ON source.company_id = company.id
                LEFT JOIN LATERAL (
                    SELECT run_id, at FROM run_source
                    WHERE source_id = source.id AND error IS NULL
                    ORDER BY run_id DESC
                    LIMIT 1
                ) AS answered ON true
                WHERE company.name = %s
                    AND source.connector = %s
                    AND source.settings = %s
                """,
                (company.name, company.connector, Jsonb(dict(company.settings))),
            ).fetchall()
        except psycopg.Error as error:
            raise StoreError(
                reason=f"the runs of {company.name} were not read: {said(error=error)}"
            ) from error
        if not rows or not rows[0][0]:
            return None
        return Streak(runs=rows[0][0], last_read_at=rows[0][1])

    def kept(self, *, company: Company) -> Sequence[Kept]:
        try:
            rows: list[tuple[Any, ...]] = self.connection.execute(
                """
                SELECT
                    posting.id, posting.external_id, posting.first_seen_at,
                    posting.last_seen_at, posting.gone_at,
                    version.number, version.title, version.place, version.url,
                    version.text, version.published_at, version.updated_at,
                    version.raw, version.first_seen_at, version.last_seen_at
                FROM company
                JOIN source ON source.company_id = company.id
                JOIN posting ON posting.source_id = source.id
                JOIN posting_version AS version ON version.posting_id = posting.id
                WHERE company.name = %s
                    AND source.connector = %s
                    AND source.settings = %s
                ORDER BY posting.id, version.number
                """,
                (company.name, company.connector, Jsonb(dict(company.settings))),
            ).fetchall()
        except psycopg.Error as error:
            raise StoreError(
                reason=(
                    f"the postings of {company.name} were not read: {said(error=error)}"
                )
            ) from error
        versions: dict[int, list[Version]] = {}
        postings: dict[int, tuple[Any, ...]] = {}
        for row in rows:
            postings[row[0]] = row[1:5]
            versions.setdefault(row[0], []).append(
                Version(
                    number=row[5],
                    posting=Posting(
                        source=company.connector,
                        source_id=row[1],
                        company=company.name,
                        title=row[6],
                        place=row[7],
                        url=row[8],
                        text=row[9],
                        published_at=row[10],
                        updated_at=row[11],
                        raw=row[12],
                    ),
                    first_seen_at=row[13],
                    last_seen_at=row[14],
                )
            )
        return [
            Kept(
                source_id=external,
                first_seen_at=first,
                last_seen_at=last,
                gone_at=gone,
                versions=tuple(versions[posting]),
            )
            for posting, (external, first, last, gone) in postings.items()
        ]

    def _one(self, query: LiteralString, values: tuple[Any, ...]) -> Any:
        """The one value a statement returns."""
        return self.connection.execute(query, values).fetchall()[0][0]

    def _source(self, *, company: Company, at: datetime) -> int:
        """The source of a company, made at its first answer, and locked until the
        transaction ends.

        The statement that changes nothing is there for its lock and for the row it
        returns: a second run that keeps the same company waits here.
        """
        known: int = self._one(
            """
            INSERT INTO company (name, added_at) VALUES (%s, %s)
            ON CONFLICT (name) DO UPDATE SET name = excluded.name
            RETURNING id
            """,
            (company.name, at),
        )
        return self._one(
            """
            INSERT INTO source (company_id, connector, settings, added_at)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (company_id, connector, settings)
            DO UPDATE SET connector = excluded.connector
            RETURNING id
            """,
            (known, company.connector, Jsonb(dict(company.settings)), at),
        )

    def _keep(
        self, *, run: int, source: int, postings: Sequence[Posting], at: datetime
    ) -> Figures:
        """Keep the postings of one answer, inside the transaction of `keep`."""
        # what is kept of this source: each posting with its last version
        before: dict[str, Last] = {
            external: Last(
                posting=posting,
                gone=gone is not None,
                version=version,
                number=number,
                content_hash=content_hash,
            )
            for external, posting, gone, version, number, content_hash in (
                self.connection.execute(
                    """
                    SELECT
                        posting.external_id, posting.id, posting.gone_at,
                        version.id, version.number, version.content_hash
                    FROM posting
                    JOIN posting_version AS version ON version.posting_id = posting.id
                    WHERE posting.source_id = %s
                        AND version.number = (
                            SELECT max(number) FROM posting_version
                            WHERE posting_id = posting.id
                        )
                    """,
                    (source,),
                ).fetchall()
            )
        }
        new = changed = back = 0
        # the postings of the answer, those that were kept before, and the versions
        # the answer shows again as they were
        present: list[int] = []
        seen: list[int] = []
        same: list[int] = []
        for posting in postings:
            last: Last | None = before.get(posting.source_id)
            if last is None:
                kept: int = self._one(
                    """
                    INSERT INTO posting
                        (source_id, external_id, first_seen_at, last_seen_at)
                    VALUES (%s, %s, %s, %s)
                    RETURNING id
                    """,
                    (source, posting.source_id, at, at),
                )
                self._version(run=run, kept=kept, number=1, posting=posting, at=at)
                present.append(kept)
                new += 1
                continue
            present.append(last.posting)
            seen.append(last.posting)
            if last.gone:
                back += 1
            if last.content_hash == posting.content_hash:
                same.append(last.version)
            else:
                self._version(
                    run=run,
                    kept=last.posting,
                    number=last.number + 1,
                    posting=posting,
                    at=at,
                )
                changed += 1
        self.connection.execute(
            "UPDATE posting_version SET last_seen_at = %s WHERE id = ANY(%s::bigint[])",
            (at, same),
        )
        self.connection.execute(
            """
            UPDATE posting SET last_seen_at = %s, gone_at = NULL
            WHERE id = ANY(%s::bigint[])
            """,
            (at, seen),
        )
        gone: int = self.connection.execute(
            """
            UPDATE posting SET gone_at = %s
            WHERE source_id = %s AND gone_at IS NULL AND id <> ALL(%s::bigint[])
            """,
            (at, source, present),
        ).rowcount
        return Figures(
            read=len(postings), new=new, changed=changed, gone=gone, back=back
        )

    def _version(
        self, *, run: int, kept: int, number: int, posting: Posting, at: datetime
    ) -> None:
        """Keep a content of a posting as its next version."""
        self.connection.execute(
            """
            INSERT INTO posting_version (
                posting_id, number, run_id, content_hash, title, place, url, text,
                published_at, updated_at, raw, first_seen_at, last_seen_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                kept,
                number,
                run,
                posting.content_hash,
                posting.title,
                posting.place,
                posting.url,
                posting.text,
                posting.published_at,
                posting.updated_at,
                Jsonb(dict(posting.raw)),
                at,
                at,
            ),
        )
