"""The schema of the database: SQL files, applied once each, in the order of their
numbers (ADR-0023).

A migration is a file of `migrations/`, named `0001_a_few_words.sql`. The database
remembers which ones it has, and the text each was applied from: a file is never
changed once it was applied, and a change of the schema is a new file. Migrations go
forward only.
"""

from collections.abc import Sequence
import hashlib
from importlib import resources
from importlib.resources.abc import Traversable
import re
from typing import NamedTuple

import psycopg

from hustleops.adapters.postgres.connection import Connection
from hustleops.domain.errors import SchemaBehindError, SchemaDiffersError, StoreError

# the name of a migration: its number in four digits, then a few words
NAMED: re.Pattern[str] = re.compile(pattern=r"(\d{4})_[a-z0-9_]+")
# two programs that migrate one database at the same moment wait for each other on
# this number, which means nothing else
LOCK = 4_857_316_502


class Migration(NamedTuple):
    """One change of the schema, as the package carries it."""

    number: int
    # the name of its file, without `.sql`
    name: str
    sql: str

    @property
    def checksum(self) -> str:
        """What says that a file is still the one that was applied: the SHA-256 of
        its text, whatever the line endings a checkout gave it.
        """
        text: str = self.sql.replace("\r\n", "\n")
        return hashlib.sha256(text.encode(encoding="utf-8")).hexdigest()


def read(*, folder: Traversable) -> list[Migration]:
    """The migrations of a folder, in the order they are applied.

    Their numbers start at 1 and leave no gap: a file that is out of place is a
    mistake of whoever wrote it, found before anything is applied.
    """
    found: list[Migration] = []
    for file in sorted(folder.iterdir(), key=lambda file: file.name):
        if not file.name.endswith(".sql"):
            continue
        name: str = file.name.removesuffix(".sql")
        named: re.Match[str] | None = NAMED.fullmatch(string=name)
        if named is None:
            raise ValueError(f"{file.name} is not named 0001_a_few_words.sql")
        found.append(
            Migration(
                number=int(named.group(1)),
                name=name,
                sql=file.read_text(encoding="utf-8"),
            )
        )
    for position, migration in enumerate(found, start=1):
        if migration.number != position:
            raise ValueError(
                f"{migration.name}.sql is migration {position}, not {migration.number}: "
                "the numbers start at 1 and leave no gap"
            )
    return found


def migrations() -> list[Migration]:
    """The migrations this version of the package carries."""
    return read(
        folder=resources.files(anchor="hustleops.adapters.postgres") / "migrations"
    )


def waiting(
    *, connection: Connection, wanted: Sequence[Migration] | None = None
) -> list[Migration]:
    """The migrations the database does not have yet, in the order to apply them.

    A database that holds a migration the package does not have, or one whose text
    is not the text it was applied from, was not made by this version of the
    package: SchemaDiffersError, and nothing is to be applied on top of it.
    """
    carried: Sequence[Migration] = migrations() if wanted is None else wanted
    try:
        known: bool = connection.execute(
            "SELECT to_regclass('schema_migration') IS NOT NULL"
        ).fetchall()[0][0]
        applied: dict[int, tuple[str, str]] = (
            {
                number: (name, checksum)
                for number, name, checksum in connection.execute(
                    "SELECT number, name, checksum FROM schema_migration"
                ).fetchall()
            }
            if known
            else {}
        )
    except psycopg.Error as error:
        raise StoreError(
            reason=f"the migrations of the database cannot be read: {said(error=error)}"
        ) from error
    by_number: dict[int, Migration] = {
        migration.number: migration for migration in carried
    }
    for number, (name, checksum) in sorted(applied.items()):
        if number not in by_number:
            raise SchemaDiffersError(
                reason=(
                    f"the database has migration {name}, which this version of the "
                    "package does not have: it was made by a newer one"
                )
            )
        if by_number[number].checksum != checksum:
            raise SchemaDiffersError(
                reason=(
                    f"migration {by_number[number].name} is not the one the database "
                    f"was given as {name}: a migration is never changed once it was "
                    "applied"
                )
            )
    return [migration for migration in carried if migration.number not in applied]


def migrate(
    *, connection: Connection, wanted: Sequence[Migration] | None = None
) -> list[Migration]:
    """Apply the migrations the database does not have, and return them.

    Each one is applied in a transaction of its own, with the line that remembers
    it: a migration that fails leaves the database as the one before it left it.
    """
    try:
        connection.execute("SELECT pg_advisory_lock(%s)", (LOCK,))
        try:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migration (
                    number integer PRIMARY KEY,
                    name text NOT NULL,
                    checksum text NOT NULL,
                    applied_at timestamptz NOT NULL DEFAULT now()
                )
                """
            )
            late: list[Migration] = waiting(connection=connection, wanted=wanted)
            for migration in late:
                apply(connection=connection, migration=migration)
            return late
        finally:
            connection.execute("SELECT pg_advisory_unlock(%s)", (LOCK,))
    except psycopg.Error as error:
        raise StoreError(
            reason=f"the database refused a statement: {said(error=error)}"
        ) from error


def apply(*, connection: Connection, migration: Migration) -> None:
    """Apply one migration, and remember it, or leave nothing of it."""
    try:
        with connection.transaction():
            # no value is given beside the text: the file is sent as it is, and may
            # hold several statements
            connection.execute(migration.sql.encode(encoding="utf-8"))
            connection.execute(
                "INSERT INTO schema_migration (number, name, checksum) VALUES (%s, %s, %s)",
                (migration.number, migration.name, migration.checksum),
            )
    except psycopg.Error as error:
        raise StoreError(
            reason=f"migration {migration.name} was not applied: {said(error=error)}"
        ) from error


def check(*, connection: Connection) -> None:
    """Refuse a database that is not at the schema of this version of the package."""
    late: list[Migration] = waiting(connection=connection)
    if late:
        names: str = ", ".join(migration.name for migration in late)
        raise SchemaBehindError(
            reason=(
                f"the database is behind this version of the package ({names} to "
                "apply): run `hustleops migrate`"
            )
        )


def said(*, error: psycopg.Error) -> str:
    """What the database answered, in one line."""
    return " ".join(str(error).split()) or type(error).__name__
