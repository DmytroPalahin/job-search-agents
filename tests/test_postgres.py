"""What is particular to PostgreSQL: the address of the database, the migrations, and
what the tables hold once an answer was kept.

What the port promises is in `tests/test_store.py`. The tests here that need a server
create their own database on it and drop it (`tests/conftest.py`); the others need
none.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from importlib import resources
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

import pytest

from hustleops.adapters.postgres import schema
from hustleops.adapters.postgres.connection import HIDDEN, connect, without_password
from hustleops.adapters.postgres.schema import Migration
from hustleops.adapters.postgres.store import PostgresStore
from hustleops.domain.errors import (
    SchemaBehindError,
    SchemaDiffersError,
    SourceRefusedError,
    StoreError,
    StoreUnavailableError,
)
from hustleops.domain.history import Figures
from tests.fakes import ACME, a_posting

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from hustleops.adapters.postgres.connection import Connection

SEEN: datetime = datetime(2026, 12, 18, 8, 0, tzinfo=UTC)
FIRST = "0001_companies_postings_and_runs"
TABLES: set[str] = {
    "company",
    "source",
    "run",
    "run_source",
    "posting",
    "posting_version",
}
# an address nothing listens at, on this machine: the first port is never open
NOBODY = "postgresql://someone:a-secret-word@127.0.0.1:1/nothing"


def tables(connection: Connection) -> set[str]:
    """The tables of the database, without the one that remembers the migrations."""
    return {
        name
        for (name,) in connection.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
        ).fetchall()
    } - {"schema_migration"}


def rows(connection: Connection, query: str) -> list[tuple[Any, ...]]:
    return connection.execute(query.encode()).fetchall()


@pytest.fixture
def empty(empty_database: str) -> Iterator[Connection]:
    """A connection to a database with nothing in it."""
    with connect(url=empty_database) as connection:
        yield connection


# the migrations the package carries: no database is needed to read them


def test_the_package_carries_its_migrations_in_order() -> None:
    carried: list[Migration] = schema.migrations()
    assert [migration.number for migration in carried] == list(
        range(1, len(carried) + 1)
    )
    assert carried[0].name == FIRST
    for migration in carried:
        assert migration.sql.strip()
        assert len(migration.checksum) == 64


def test_the_folder_of_the_migrations_holds_sql_files_and_nothing_else() -> None:
    folder = resources.files(anchor="hustleops.adapters.postgres") / "migrations"
    assert sorted(file.name for file in folder.iterdir()) == [
        f"{migration.name}.sql" for migration in schema.migrations()
    ]


def test_a_migration_is_the_same_whatever_the_line_endings_of_a_checkout() -> None:
    unix: Migration = Migration(number=1, name="0001_a", sql="CREATE TABLE a ();\n")
    windows: Migration = Migration(
        number=1, name="0001_a", sql="CREATE TABLE a ();\r\n"
    )
    other: Migration = Migration(number=1, name="0001_a", sql="CREATE TABLE b ();\n")
    assert unix.checksum == windows.checksum
    assert unix.checksum != other.checksum


def test_the_migrations_of_a_folder_are_read_in_the_order_of_their_numbers(
    tmp_path: Path,
) -> None:
    (tmp_path / "0002_the_second.sql").write_text(data="SELECT 2;", encoding="utf-8")
    (tmp_path / "0001_the_first.sql").write_text(data="SELECT 1;", encoding="utf-8")
    (tmp_path / "README.md").write_text(data="not a migration", encoding="utf-8")
    assert schema.read(folder=tmp_path) == [
        Migration(number=1, name="0001_the_first", sql="SELECT 1;"),
        Migration(number=2, name="0002_the_second", sql="SELECT 2;"),
    ]


@pytest.mark.parametrize(
    argnames=("names", "said"),
    argvalues=[
        (["0001_first.sql", "0003_third.sql"], "0003_third.sql is migration 2, not 3"),
        (["0002_second.sql"], "0002_second.sql is migration 1, not 2"),
        (["0001_a.sql", "0001_b.sql"], "0001_b.sql is migration 2, not 1"),
        (["first.sql"], "first.sql is not named 0001_a_few_words.sql"),
        (["0001-First.sql"], "0001-First.sql is not named 0001_a_few_words.sql"),
        (["1_first.sql"], "1_first.sql is not named 0001_a_few_words.sql"),
    ],
    ids=["a gap", "no first one", "a number twice", "no number", "capitals", "short"],
)
def test_a_migration_out_of_place_is_found_before_anything_is_applied(
    tmp_path: Path, names: list[str], said: str
) -> None:
    for name in names:
        (tmp_path / name).write_text(data="SELECT 1;", encoding="utf-8")
    with pytest.raises(expected_exception=ValueError, match=said):
        schema.read(folder=tmp_path)


# the address of the database


@pytest.mark.parametrize(
    argnames="url",
    argvalues=[
        "",
        "hustleops",
        "postgres//someone:a-secret-word@127.0.0.1/nothing",
        "https://someone:a-secret-word@127.0.0.1/nothing",
        "sqlite:///a-secret-word.db",
        "postgresql:///nothing",
        "postgresql://someone:a-secret-word@[127.0.0.1/nothing",
    ],
    ids=[
        "nothing",
        "a word",
        "a scheme written wrong",
        "an address of the web",
        "another database",
        "no host",
        "a host that does not close",
    ],
)
def test_an_address_that_is_not_one_of_postgresql_is_refused_without_being_shown(
    url: str,
) -> None:
    with pytest.raises(expected_exception=StoreUnavailableError) as refused:
        connect(url=url)
    assert refused.value.reason.startswith("the address of the database is not one")
    assert "a-secret-word" not in str(refused.value)


def test_an_address_the_driver_cannot_read_is_refused_without_being_shown() -> None:
    """The driver quotes the address it could not read: its words are not repeated."""
    with pytest.raises(expected_exception=StoreUnavailableError) as refused:
        connect(url="postgresql://someone:a-secret-word@127.0.0.1:1/nothing?nonsense=1")
    assert refused.value.reason == (
        "the address of the database is not one PostgreSQL understands"
    )
    assert refused.value.__cause__ is None


def test_a_database_nobody_answers_at_is_unavailable() -> None:
    with pytest.raises(expected_exception=StoreUnavailableError) as refused:
        connect(url=NOBODY)
    assert refused.value.reason.startswith("the database cannot be reached: ")
    assert "127.0.0.1" in refused.value.reason
    assert "a-secret-word" not in str(refused.value)
    with pytest.raises(expected_exception=StoreUnavailableError):
        PostgresStore.open(url=NOBODY)


def test_a_password_is_taken_out_of_what_the_driver_says() -> None:
    said: str = 'no access for "someone" with a-secret-word'
    assert without_password(text=said, url=NOBODY) == (
        f'no access for "someone" with {HIDDEN}'
    )
    assert without_password(text=said, url="postgresql://127.0.0.1/nothing") == said
    assert without_password(text=said, url="postgresql://[127.0.0.1") == HIDDEN


def test_a_login_the_server_refuses_is_unavailable_and_keeps_the_password_unsaid(
    empty_database: str,
) -> None:
    parts = urlsplit(url=empty_database)
    wrong: str = parts._replace(
        netloc=f"{parts.username}:a-secret-word@{parts.hostname}:{parts.port}"
    ).geturl()
    with pytest.raises(expected_exception=StoreUnavailableError) as refused:
        connect(url=wrong)
    assert "a-secret-word" not in str(refused.value)


def test_the_clock_of_a_connection_is_utc(empty: Connection) -> None:
    assert rows(empty, "SHOW timezone") == [("UTC",)]
    assert rows(empty, "SELECT now()")[0][0].utcoffset() == timedelta(0)


# the migrations, applied


def test_a_database_with_nothing_in_it_waits_for_every_migration(
    empty: Connection,
) -> None:
    assert schema.waiting(connection=empty) == schema.migrations()
    # asking changed nothing
    assert rows(
        empty, "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'"
    ) == [(0,)]


def test_the_migrations_make_the_tables_and_are_remembered(empty: Connection) -> None:
    applied: list[Migration] = schema.migrate(connection=empty)
    assert applied == schema.migrations()
    assert tables(empty) == TABLES
    assert rows(empty, "SELECT number, name, checksum FROM schema_migration") == [
        (migration.number, migration.name, migration.checksum) for migration in applied
    ]
    assert schema.waiting(connection=empty) == []


def test_a_migration_is_applied_once(empty: Connection) -> None:
    schema.migrate(connection=empty)
    assert schema.migrate(connection=empty) == []
    assert rows(empty, "SELECT count(*) FROM schema_migration") == [
        (len(schema.migrations()),)
    ]


def test_only_what_is_waiting_is_applied(empty: Connection) -> None:
    first: Migration = Migration(
        number=1, name="0001_a_table", sql="CREATE TABLE a (id integer);"
    )
    second: Migration = Migration(
        number=2,
        name="0002_two_statements",
        sql="CREATE TABLE b (id integer);\nINSERT INTO b VALUES (7);\n",
    )
    assert schema.migrate(connection=empty, wanted=[first]) == [first]
    assert schema.migrate(connection=empty, wanted=[first, second]) == [second]
    assert tables(empty) == {"a", "b"}
    assert rows(empty, "SELECT id FROM b") == [(7,)]


def test_a_migration_that_fails_leaves_nothing_of_itself(empty: Connection) -> None:
    first: Migration = Migration(
        number=1, name="0001_a_table", sql="CREATE TABLE a (id integer);"
    )
    broken: Migration = Migration(
        number=2,
        name="0002_broken",
        sql="CREATE TABLE b (id integer);\nINSERT INTO nowhere VALUES (1);\n",
    )
    with pytest.raises(expected_exception=StoreError) as refused:
        schema.migrate(connection=empty, wanted=[first, broken])
    assert refused.value.reason.startswith("migration 0002_broken was not applied: ")
    assert "nowhere" in refused.value.reason
    # the first one stays, the table of the second was taken back with it
    assert tables(empty) == {"a"}
    assert rows(empty, "SELECT name FROM schema_migration") == [("0001_a_table",)]
    # and the database is not left locked for the next one who migrates
    assert schema.migrate(connection=empty, wanted=[first]) == []


def test_a_migration_changed_after_it_was_applied_is_refused(
    empty: Connection,
) -> None:
    first: Migration = Migration(
        number=1, name="0001_a_table", sql="CREATE TABLE a (id integer);"
    )
    schema.migrate(connection=empty, wanted=[first])
    rewritten: Migration = first._replace(sql="CREATE TABLE a (id bigint);")
    with pytest.raises(expected_exception=SchemaDiffersError) as refused:
        schema.migrate(connection=empty, wanted=[rewritten])
    assert refused.value.reason == (
        "migration 0001_a_table is not the one the database was given as "
        "0001_a_table: a migration is never changed once it was applied"
    )


def test_a_database_made_by_a_newer_version_is_refused(empty: Connection) -> None:
    carried: list[Migration] = schema.migrations()
    later: Migration = Migration(
        number=len(carried) + 1,
        name=f"{len(carried) + 1:04d}_of_next_year",
        sql="CREATE TABLE later (id integer);",
    )
    schema.migrate(connection=empty, wanted=[*carried, later])
    with pytest.raises(expected_exception=SchemaDiffersError) as refused:
        schema.migrate(connection=empty)
    assert f"the database has migration {later.name}" in refused.value.reason
    with pytest.raises(expected_exception=SchemaDiffersError):
        schema.check(connection=empty)


def test_a_database_that_cannot_be_asked_is_a_store_error(empty_database: str) -> None:
    connection: Connection = connect(url=empty_database)
    connection.close()
    with pytest.raises(expected_exception=StoreError) as refused:
        schema.waiting(connection=connection)
    assert refused.value.reason.startswith(
        "the migrations of the database cannot be read: "
    )
    with pytest.raises(expected_exception=StoreError) as refused:
        schema.migrate(connection=connection)
    assert refused.value.reason.startswith("the database refused a statement: ")


# the store, opened


def test_the_store_does_not_open_on_a_database_that_is_behind(
    empty_database: str,
) -> None:
    with pytest.raises(expected_exception=SchemaBehindError) as refused:
        PostgresStore.open(url=empty_database)
    assert refused.value.reason == (
        f"the database is behind this version of the package ({FIRST} to apply): "
        "run `hustleops migrate`"
    )


def test_the_store_opens_on_a_database_at_the_schema_of_the_package(
    migrated_database: str,
) -> None:
    with PostgresStore.open(url=migrated_database) as store:
        assert store.connection.closed is False
        kept: PostgresStore = store
    assert kept.connection.closed is True


def test_a_store_that_was_closed_fails_as_a_store(
    postgres_store: PostgresStore,
) -> None:
    """No error of the driver leaves the adapter."""
    postgres_store.close()
    with pytest.raises(expected_exception=StoreError):
        postgres_store.start_run(at=SEEN)
    with pytest.raises(expected_exception=StoreError):
        postgres_store.finish_run(run=1, at=SEEN)
    with pytest.raises(expected_exception=StoreError):
        postgres_store.keep(run=1, company=ACME, postings=[a_posting()], at=SEEN)
    with pytest.raises(expected_exception=StoreError):
        postgres_store.keep_failure(
            run=1,
            company=ACME,
            error=SourceRefusedError(
                source="fake", company="Acme Robotics", reason="forbidden"
            ),
            at=SEEN,
        )
    with pytest.raises(expected_exception=StoreError):
        postgres_store.kept(company=ACME)
    with pytest.raises(expected_exception=StoreError):
        postgres_store.streak(company=ACME)


# what the tables hold


def test_an_answer_is_kept_in_the_tables_the_migrations_made(
    postgres_store: PostgresStore,
) -> None:
    run: int = postgres_store.start_run(at=SEEN)
    posting = a_posting()
    postgres_store.keep(run=run, company=ACME, postings=[posting], at=SEEN)
    postgres_store.finish_run(run=run, at=SEEN + timedelta(seconds=9))
    connection: Connection = postgres_store.connection
    assert rows(connection, "SELECT name, added_at FROM company") == [
        ("Acme Robotics", SEEN)
    ]
    assert rows(connection, "SELECT connector, settings FROM source") == [
        ("fake", {"board": "acmerobotics"})
    ]
    assert rows(connection, "SELECT started_at, finished_at FROM run") == [
        (SEEN, SEEN + timedelta(seconds=9))
    ]
    assert rows(
        connection,
        "SELECT external_id, first_seen_at, last_seen_at, gone_at FROM posting",
    ) == [("4012", SEEN, SEEN, None)]
    assert rows(
        connection,
        "SELECT number, run_id, content_hash, title, place, url, raw FROM posting_version",
    ) == [
        (
            1,
            run,
            posting.content_hash,
            posting.title,
            posting.place,
            posting.url,
            posting.raw,
        )
    ]
    assert rows(
        connection,
        "SELECT run_id, at, read, new, changed, gone, back, error, reason FROM run_source",
    ) == [(run, SEEN, 1, 1, 0, 0, 0, None, None)]


def test_a_failure_is_kept_with_the_name_of_its_error_and_its_reason(
    postgres_store: PostgresStore,
) -> None:
    run: int = postgres_store.start_run(at=SEEN)
    postgres_store.keep_failure(
        run=run,
        company=ACME,
        error=SourceRefusedError(
            source="fake", company="Acme Robotics", reason="the source forbids (403)"
        ),
        at=SEEN,
    )
    assert rows(
        postgres_store.connection,
        "SELECT run_id, at, read, new, changed, gone, back, error, reason FROM run_source",
    ) == [
        (
            run,
            SEEN,
            None,
            None,
            None,
            None,
            None,
            "SourceRefusedError",
            "the source forbids (403)",
        )
    ]
    # a run that was not closed says so
    assert rows(postgres_store.connection, "SELECT finished_at FROM run") == [(None,)]


def test_an_answer_the_database_refuses_is_not_kept_in_part(
    postgres_store: PostgresStore,
) -> None:
    """PostgreSQL keeps no text with a zero byte in it: the posting that has one
    takes the others of its answer with it, and the store stays as it was.
    """
    run: int = postgres_store.start_run(at=SEEN)
    with pytest.raises(expected_exception=StoreError) as refused:
        postgres_store.keep(
            run=run,
            company=ACME,
            postings=[a_posting(), a_posting(source_id="4013", text="a\x00b")],
            at=SEEN,
        )
    assert refused.value.reason.startswith(
        "the postings of Acme Robotics were not kept: "
    )
    connection: Connection = postgres_store.connection
    assert rows(
        connection,
        """
        SELECT
            (SELECT count(*) FROM company), (SELECT count(*) FROM source),
            (SELECT count(*) FROM posting), (SELECT count(*) FROM posting_version),
            (SELECT count(*) FROM run_source)
        """,
    ) == [(0, 0, 0, 0, 0)]
    # the run is still there, and still usable
    assert (
        postgres_store.keep(run=run, company=ACME, postings=[a_posting()], at=SEEN).new
        == 1
    )


def test_a_run_that_ends_before_it_started_is_refused_by_the_database(
    postgres_store: PostgresStore,
) -> None:
    run: int = postgres_store.start_run(at=SEEN)
    with pytest.raises(expected_exception=StoreError):
        postgres_store.finish_run(run=run, at=SEEN - timedelta(seconds=1))


def test_two_stores_on_one_database_see_what_the_other_kept(
    migrated_database: str, postgres_store: PostgresStore
) -> None:
    """Each answer is committed when `keep` returns: nothing waits for the end of
    the run.
    """
    run: int = postgres_store.start_run(at=SEEN)
    postgres_store.keep(run=run, company=ACME, postings=[a_posting()], at=SEEN)
    with PostgresStore.open(url=migrated_database) as other:
        assert [kept.source_id for kept in other.kept(company=ACME)] == ["4012"]
        assert other.start_run(at=SEEN) == run + 1


def test_two_runs_keep_the_answers_of_one_company_one_after_the_other(
    migrated_database: str, postgres_store: PostgresStore
) -> None:
    """The second waits for the first: here it is given a fifth of a second, and the
    first is held open by the transaction around it.
    """
    run: int = postgres_store.start_run(at=SEEN)
    with PostgresStore.open(url=migrated_database) as other:
        other.connection.execute("SET lock_timeout = '200ms'")
        with postgres_store.connection.transaction():
            postgres_store.keep(run=run, company=ACME, postings=[a_posting()], at=SEEN)
            with pytest.raises(expected_exception=StoreError) as refused:
                other.keep(
                    run=other.start_run(at=SEEN),
                    company=ACME,
                    postings=[],
                    at=SEEN,
                )
        assert "lock timeout" in refused.value.reason
        # once the first is kept, the second reads what it kept
        assert other.keep(
            run=other.start_run(at=SEEN), company=ACME, postings=[], at=SEEN
        ) == Figures(read=0, new=0, changed=0, gone=1, back=0)
