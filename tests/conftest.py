"""What holds for every test: none of them calls the network, and the tests that need a
database get one of their own.

A test that reached a source would depend on the day it runs, would show the source a
program that asks for nothing, and could put the answer of a real company on a screen
or in a log. A test gives the client a script in place of the network (`tests/fakes.py`);
one that forgets fails here, before a byte leaves.

The store is tested on a real PostgreSQL (ADR-0025), on a server of this machine: the
driver connects to it outside Python, so the rule above does not stop it, and the
address names the host by its number, since looking a name up is refused. The tests
create each database they use and drop it (`tests/database.py`). Without a server they
are skipped on a laptop, with the command that starts one, and fail in CI.
"""

from collections.abc import Callable, Iterator
import os
import socket
from typing import Never

import pytest

from hustleops.adapters.postgres.connection import connect
from hustleops.adapters.postgres.schema import migrate
from hustleops.adapters.postgres.store import PostgresStore
from tests.database import answers, databases, server_of, without_a_server

# the tables the store writes to, emptied before each test that is given the store
TABLES = b"TRUNCATE posting_version, posting, run_source, run, source, company RESTART IDENTITY"


class NetworkCalledError(AssertionError):
    """A test tried to reach the network."""


def refuse(*arguments: object, **named: object) -> Never:
    """Stand in for what opens a connection or looks up a name, and refuse."""
    raise NetworkCalledError(
        "a test tried to reach the network: give the client a script "
        "(tests/fakes.py) in place of it"
    )


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Refuse, for the time of each test, to connect a socket or to look up a name."""
    monkeypatch.setattr(target=socket.socket, name="connect", value=refuse)
    monkeypatch.setattr(target=socket.socket, name="connect_ex", value=refuse)
    monkeypatch.setattr(target=socket, name="getaddrinfo", value=refuse)


@pytest.fixture(scope="session")
def server() -> str:
    """The address of a PostgreSQL the tests may create databases on."""
    address: str = server_of(environment=os.environ)
    if not answers(server=address):
        without_a_server(environment=os.environ)
    return address


@pytest.fixture(scope="session")
def new_database(server: str) -> Iterator[Callable[[], str]]:
    """Create a database of the tests each time it is called, and return its address.

    All of them are dropped when the session ends.
    """
    with databases(server=server) as create:
        yield create


@pytest.fixture
def empty_database(new_database: Callable[[], str]) -> str:
    """The address of a database with nothing in it: no table, no migration."""
    return new_database()


@pytest.fixture(scope="session")
def migrated_database(new_database: Callable[[], str]) -> str:
    """The address of a database at the schema of the package, for the session."""
    address: str = new_database()
    with connect(url=address) as connection:
        migrate(connection=connection)
    return address


@pytest.fixture
def postgres_store(migrated_database: str) -> Iterator[PostgresStore]:
    """The store on PostgreSQL, with nothing kept in it."""
    with PostgresStore.open(url=migrated_database) as store:
        store.connection.execute(TABLES)
        yield store
