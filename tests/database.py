"""The PostgreSQL of the tests: where it is, what a test does without it, and how a test
gets a database nobody else has.

The store is tested on a real PostgreSQL (ADR-0025): the server `make db` starts on a
laptop, a service container in CI. The tests never read or write a database that was
there before them: each one they use is created by them, under a name drawn at random,
and dropped when they are done with it.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import TYPE_CHECKING, Never
from urllib.parse import urlsplit
import uuid

import psycopg
import pytest

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Mapping

# the variable that names the server the tests create their databases on: an address
# with a user that may create a database, and a database to connect to for that
SERVER_VARIABLE = "HUSTLEOPS_TEST_DATABASE_URL"
# without it: the server of compose.yaml. The host is written as a number: psycopg
# looks a name up through Python, which no test may do (tests/conftest.py)
COMPOSE_SERVER = "postgresql://hustleops:hustleops@127.0.0.1:54320/postgres"
# what GitHub sets in every job, and nobody sets on a laptop
CI_VARIABLE = "CI"
# how a database of the tests is named, before the letters drawn at random
PREFIX = "hustleops_test_"


def server_of(*, environment: Mapping[str, str]) -> str:
    """The address of the server of the tests: the one that is named, or Compose's."""
    return environment.get(SERVER_VARIABLE) or COMPOSE_SERVER


def answers(*, server: str) -> bool:
    """Whether a PostgreSQL answers at an address, and lets the tests in."""
    try:
        psycopg.connect(conninfo=server, connect_timeout=3).close()
    except psycopg.Error:
        return False
    return True


def without_a_server(*, environment: Mapping[str, str]) -> Never:
    """Leave a test that needs a server when none answers.

    On a laptop the test is skipped, with the command that starts a server: the rest
    of the suite says what it can. In CI it fails: a run that skipped the tests of the
    store would be green without having checked it.
    """
    said: str = (
        "no PostgreSQL answers at the address of the tests: `make db` starts the "
        f"one of compose.yaml, {SERVER_VARIABLE} names another"
    )
    if environment.get(CI_VARIABLE):
        pytest.fail(reason=said, pytrace=False)
    pytest.skip(reason=said)


@contextmanager
def databases(*, server: str) -> Generator[Callable[[], str]]:
    """Give a function that creates a database on the server and returns its address.

    Each database has a name nobody else has, and all of them are dropped on the way
    out, with whoever is still connected to them.
    """
    made: list[str] = []

    def create() -> str:
        name: str = f"{PREFIX}{uuid.uuid4().hex[:12]}"
        with psycopg.connect(conninfo=server, autocommit=True) as admin:
            # the name is made here, of letters and digits: it is safe to write
            admin.execute(f'CREATE DATABASE "{name}"'.encode())
        made.append(name)
        return urlsplit(url=server)._replace(path=f"/{name}").geturl()

    try:
        yield create
    finally:
        with psycopg.connect(conninfo=server, autocommit=True) as admin:
            for name in made:
                admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'.encode())
