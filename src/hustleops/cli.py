"""The command line of HustleOps.

    hustleops --version    print the version of the package
    hustleops --help       print what the command line can do
    hustleops migrate      bring the schema of the database up to date

A command arrives with the feature it runs: collecting the postings, reading them,
scoring them, sending them. Without a command, the command line prints its help.

A command returns an exit code that says what happened: 0 when it did what it was
asked, 2 when it was asked wrong (an option that does not exist, a setting that is
missing), 3 when the database could not be used.
"""

from __future__ import annotations

import argparse
import sys
from typing import TYPE_CHECKING

from hustleops import __version__
from hustleops.adapters.postgres import schema
from hustleops.adapters.postgres.connection import connect
from hustleops.domain.errors import StoreError
from hustleops.settings import TOKEN_VARIABLES, read_settings

if TYPE_CHECKING:
    from pydantic import SecretStr

    from hustleops.adapters.postgres.connection import Connection

DESCRIPTION = "AI agents that run the job hunt like production ops."

# what a command answers to the shell
DONE = 0
ASKED_WRONG = 2
NO_DATABASE = 3


def parser() -> argparse.ArgumentParser:
    """The options and the commands of the command line."""
    options = argparse.ArgumentParser(prog="hustleops", description=DESCRIPTION)
    options.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    commands = options.add_subparsers(
        dest="command", title="commands", metavar="<command>"
    )
    commands.add_parser(
        name="migrate",
        help="bring the schema of the database up to date",
        description=(
            "Apply to the database of HUSTLEOPS_DATABASE_URL the migrations it does "
            "not have yet, in their order. Nothing else changes the schema."
        ),
    )
    return options


def say(line: str) -> None:
    """Write a line of what a command found, on the standard output."""
    sys.stdout.write(f"{line}\n")


def complain(*, about: str) -> None:
    """Say on the error output what went wrong, as a command line does."""
    sys.stderr.write(f"hustleops: {about}\n")


def database_url() -> str | None:
    """The address of the database, as the environment gives it."""
    url: SecretStr | None = read_settings().tokens.database_url
    return url.get_secret_value() if url is not None else None


def migrate() -> int:
    """Apply the migrations the database does not have, and say which."""
    url: str | None = database_url()
    if url is None:
        variable: str = TOKEN_VARIABLES["database_url"]
        complain(about=f"{variable} is not set: it is the address of the database")
        return ASKED_WRONG
    try:
        connection: Connection = connect(url=url)
        try:
            applied: list[schema.Migration] = schema.migrate(connection=connection)
        finally:
            connection.close()
    except StoreError as error:
        complain(about=error.reason)
        return NO_DATABASE
    for migration in applied:
        say(f"applied {migration.name}")
    carried: int = len(schema.migrations())
    say(
        f"the schema is up to date: {carried} of {carried} migrations, "
        f"{len(applied)} applied now"
    )
    return DONE


def main(argv: list[str] | None = None) -> int:
    """Run the command line with these arguments, or with those of the process.

    Returns the exit code. `--version` and `--help` print and leave by themselves,
    as argparse writes them: with SystemExit.
    """
    options: argparse.ArgumentParser = parser()
    asked: argparse.Namespace = options.parse_args(args=argv)
    if asked.command == "migrate":
        return migrate()
    options.print_help()
    return DONE
