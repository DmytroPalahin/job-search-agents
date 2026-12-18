"""The database of a developer and the one of the tests: one PostgreSQL, named the same
in every place, and tests that leave nothing behind on it.

`compose.yaml` starts the database, the Makefile migrates it, CI runs the same image as
a service container, and the tests of the store create their own databases on whichever
server they are given (ADR-0025). Each of these files names an image, a port or an
address: nothing but these tests would notice one of them moving alone.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from typing import TYPE_CHECKING
from urllib.parse import SplitResult, urlsplit

import psycopg
import pytest

from tests.database import (
    CI_VARIABLE,
    COMPOSE_SERVER,
    PREFIX,
    SERVER_VARIABLE,
    answers,
    databases,
    server_of,
    without_a_server,
)
from tools import ROOT

if TYPE_CHECKING:
    from collections.abc import Callable

COMPOSE: str = (ROOT / "compose.yaml").read_text(encoding="utf-8")
WORKFLOW: str = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
MAKEFILE: str = (ROOT / "Makefile").read_text(encoding="utf-8")
# an image named by its version and by its digest: a tag alone can be moved
IMAGE: re.Pattern[str] = re.compile(
    pattern=r"^ +image: (postgres:\d+\.\d+@sha256:[0-9a-f]{64})$", flags=re.MULTILINE
)
# the address of the database `make db` starts, as the documents write it
DEVELOPMENT = "postgresql://hustleops:hustleops@127.0.0.1:54320/hustleops"
MAKE: str | None = shutil.which(cmd="make")
# what a run of make hands to the commands it starts, the tests among them (`make test`,
# and `make coverage` in CI): a make started by a test must not read it
OF_MAKE: tuple[str, ...] = ("MAKEFLAGS", "MFLAGS", "MAKELEVEL")


def value_of(key: str, *, text: str) -> str:
    """The one value a file of YAML gives a key."""
    found: list[str] = re.findall(
        pattern=rf"^ +{key}: (\S+)(?: #.*)?$", string=text, flags=re.MULTILINE
    )
    assert len(found) == 1, f"{key} is written {len(found)} times"
    return found[0]


def commands_of(target: str, *arguments: str, **environment: str) -> list[str]:
    """The commands a target of the Makefile would run, without running them."""
    clean: dict[str, str] = {
        name: value for name, value in os.environ.items() if name not in OF_MAKE
    }
    shown: subprocess.CompletedProcess[str] = subprocess.run(
        args=[
            str(object=MAKE),
            "--no-print-directory",
            "--dry-run",
            target,
            *arguments,
        ],
        cwd=ROOT,
        env=clean | environment,
        capture_output=True,
        text=True,
        check=True,
    )
    return shown.stdout.splitlines()


def names(server: str) -> set[str]:
    """The databases of a server."""
    with psycopg.connect(conninfo=server, autocommit=True) as admin:
        return {name for (name,) in admin.execute("SELECT datname FROM pg_database")}


# one PostgreSQL, named the same everywhere


def test_compose_names_its_image_by_version_and_by_digest() -> None:
    assert len(IMAGE.findall(string=COMPOSE)) == 1


def test_ci_runs_the_tests_on_the_image_of_compose() -> None:
    """Dependabot moves the image of compose.yaml and does not read the workflow."""
    assert IMAGE.findall(string=WORKFLOW) == IMAGE.findall(string=COMPOSE)


def test_the_database_of_compose_listens_on_this_machine_only() -> None:
    """A port published without an address is open to the network of the machine."""
    assert re.findall(pattern=r"^ +- (\S+)$", string=COMPOSE, flags=re.MULTILINE) == [
        '"127.0.0.1:54320:5432"',
        "db:/var/lib/postgresql",
    ]


@pytest.mark.parametrize(
    argnames="text", argvalues=[COMPOSE, WORKFLOW], ids=["compose", "ci"]
)
def test_the_database_has_the_user_and_the_name_the_addresses_give(text: str) -> None:
    address: SplitResult = urlsplit(url=DEVELOPMENT)
    assert value_of("POSTGRES_USER", text=text) == address.username
    assert value_of("POSTGRES_PASSWORD", text=text) == address.password
    assert value_of("POSTGRES_DB", text=text) == address.path.removeprefix("/")


def test_every_place_gives_the_database_of_compose_the_same_address() -> None:
    assert f"DEV_DATABASE_URL := {DEVELOPMENT}\n" in MAKEFILE
    assert f"# Its address is {DEVELOPMENT}." in COMPOSE
    example: str = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert f"# the database `make db` starts: {DEVELOPMENT}\n" in example
    # the tests connect to the same server, by the database every server has
    assert DEVELOPMENT.removesuffix("/hustleops") + "/postgres" == COMPOSE_SERVER


def test_ci_gives_the_tests_the_server_of_its_service_container() -> None:
    given: SplitResult = urlsplit(url=value_of(SERVER_VARIABLE, text=WORKFLOW))
    assert (given.username, given.password) == ("hustleops", "hustleops")
    assert f"          - {given.port}:5432\n" in WORKFLOW
    assert given.path == "/postgres"


@pytest.mark.parametrize(
    argnames="address",
    argvalues=[COMPOSE_SERVER, value_of(SERVER_VARIABLE, text=WORKFLOW), DEVELOPMENT],
    ids=["the tests on a laptop", "the tests in CI", "make db"],
)
def test_an_address_names_the_host_by_its_number(address: str) -> None:
    """psycopg looks a name up through Python, which no test may do; and `localhost`
    may be another address than the one the port is published on.
    """
    assert urlsplit(url=address).hostname == "127.0.0.1"


@pytest.mark.skipif(condition=MAKE is None, reason="make is needed")
def test_make_db_migrates_the_database_of_compose_whatever_the_environment_names() -> (
    None
):
    """The address of the environment may be the one of a database with real postings."""
    assert commands_of(
        "db", "UV=uv", HUSTLEOPS_DATABASE_URL="postgresql://elsewhere/real"
    ) == [
        "docker compose up --detach --wait db",
        f"HUSTLEOPS_DATABASE_URL={DEVELOPMENT} uv run hustleops migrate",
    ]


@pytest.mark.skipif(condition=MAKE is None, reason="make is needed")
def test_make_db_stop_keeps_what_the_database_holds() -> None:
    """`--volumes` would drop it."""
    assert commands_of("db-stop") == ["docker compose down"]


def test_dependabot_follows_the_image_of_compose_within_its_major_version() -> None:
    watched: str = (ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
    entry: str = watched.split(sep="  - package-ecosystem: docker-compose\n")[1]
    assert "      - dependency-name: postgres\n" in entry
    assert '        update-types: ["version-update:semver-major"]\n' in entry


# the server of the tests


def test_the_tests_use_the_server_of_compose_unless_another_is_named() -> None:
    assert server_of(environment={}) == COMPOSE_SERVER
    assert server_of(environment={SERVER_VARIABLE: ""}) == COMPOSE_SERVER
    other = "postgresql://someone@127.0.0.1:5999/postgres"
    assert server_of(environment={SERVER_VARIABLE: other}) == other


def test_an_address_nobody_answers_at_is_not_a_server() -> None:
    assert answers(server="postgresql://someone@127.0.0.1:1/postgres") is False
    assert answers(server="not an address") is False


def test_without_a_server_the_tests_of_the_store_are_skipped_on_a_laptop() -> None:
    with pytest.raises(expected_exception=pytest.skip.Exception) as left:
        without_a_server(environment={})
    assert "`make db` starts the one of compose.yaml" in str(left.value)
    assert SERVER_VARIABLE in str(left.value)


def test_without_a_server_the_tests_of_the_store_fail_in_ci() -> None:
    """A run that skipped them would be green without having checked the store."""
    with pytest.raises(expected_exception=pytest.fail.Exception) as left:
        without_a_server(environment={CI_VARIABLE: "true"})
    assert "no PostgreSQL answers at the address of the tests" in str(left.value)


def test_ci_is_where_the_variable_of_github_is_set() -> None:
    assert CI_VARIABLE == "CI"
    assert f"      {SERVER_VARIABLE}: " in WORKFLOW


# the databases of the tests


def test_a_database_of_the_tests_is_new_and_has_a_name_of_its_own(
    server: str, new_database: Callable[[], str]
) -> None:
    before: set[str] = names(server)
    first: SplitResult = urlsplit(url=new_database())
    second: SplitResult = urlsplit(url=new_database())
    made: set[str] = {first.path.removeprefix("/"), second.path.removeprefix("/")}
    assert len(made) == 2
    assert all(name.startswith(PREFIX) for name in made)
    assert not made & before
    assert names(server) - before >= made
    # on the same server, as the same user
    assert (first.hostname, first.port, first.username) == (
        urlsplit(url=server).hostname,
        urlsplit(url=server).port,
        urlsplit(url=server).username,
    )
    with psycopg.connect(conninfo=first.geturl()) as connection:
        assert connection.execute(
            "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'"
        ).fetchall() == [(0,)]


def test_the_databases_of_the_tests_are_dropped_and_no_other(server: str) -> None:
    before: set[str] = names(server)
    with databases(server=server) as create:
        made: set[str] = {
            urlsplit(url=create()).path.removeprefix("/"),
            urlsplit(url=create()).path.removeprefix("/"),
        }
        assert names(server) == before | made
    assert names(server) == before


def test_a_database_of_the_tests_is_dropped_with_a_connection_left_open(
    server: str,
) -> None:
    """A test that failed before it closed its store does not leave a database."""
    with databases(server=server) as create:
        address: str = create()
        left_open: psycopg.Connection[tuple[object, ...]] = psycopg.connect(
            conninfo=address
        )
    assert urlsplit(url=address).path.removeprefix("/") not in names(server)
    left_open.close()


def test_a_database_is_dropped_when_the_tests_that_used_it_fail(server: str) -> None:
    address: str = ""

    def use() -> None:
        nonlocal address
        with databases(server=server) as create:
            address = create()
            raise AssertionError

    with pytest.raises(expected_exception=AssertionError):
        use()
    assert address
    assert urlsplit(url=address).path.removeprefix("/") not in names(server)
