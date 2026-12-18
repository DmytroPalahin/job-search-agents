"""The command line of HustleOps.

    hustleops --version    print the version of the package
    hustleops --help       print what the command line can do
    hustleops migrate      bring the schema of the database up to date
    hustleops collect      read the companies of the watchlist and keep their postings

A command arrives with the feature it runs: reading the postings, scoring them,
sending them. Without a command, the command line prints its help.

A command returns an exit code that says what happened:

    0  it did what it was asked
    1  collect: at least one company was not read; the postings of the others are kept
    2  it was asked wrong: an option that does not exist, a private file that is
       refused, a setting that is missing
    3  the database could not be used: it does not answer, its schema is behind, or
       it refused what it was given

What a command found goes to the standard output; what stopped it, to the error
output.
"""

from __future__ import annotations

import argparse
from datetime import UTC
import sys
from typing import TYPE_CHECKING

from hustleops import __version__
from hustleops.adapters.http_client import HttpClient
from hustleops.adapters.postgres import schema
from hustleops.adapters.postgres.connection import connect
from hustleops.adapters.postgres.store import PostgresStore
from hustleops.adapters.sources import CONNECTORS
from hustleops.domain.errors import StoreError
from hustleops.pipeline.collect import collect as collect_postings, utc_now
from hustleops.settings import TOKEN_VARIABLES, SettingsError, read_settings

if TYPE_CHECKING:
    from collections.abc import Sequence
    from datetime import datetime

    from pydantic import SecretStr

    from hustleops.adapters.postgres.connection import Connection
    from hustleops.domain.history import Figures
    from hustleops.domain.watchlist import Company, Watchlist
    from hustleops.pipeline.collect import Collected, Outcome
    from hustleops.ports.source import Source

DESCRIPTION = "AI agents that run the job hunt like production ops."

# what a command answers to the shell
DONE = 0
NOT_ALL_READ = 1
ASKED_WRONG = 2
NO_DATABASE = 3

# the columns of the summary of a run: who, through what, and the figures of an answer
FIGURES: tuple[str, ...] = ("read", "new", "changed", "gone", "back")
# between two columns
GAP = "  "


class NotWatchedError(Exception):
    """An option names a company or a connector the watchlist does not have."""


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
    collect = commands.add_parser(
        name="collect",
        help="read the companies of the watchlist and keep their postings",
        description=(
            "Read each company of the watchlist at its source, keep its postings in "
            "the database of HUSTLEOPS_DATABASE_URL, and print what changed: the "
            "postings read, and those that are new, changed, gone and back. A "
            "company that cannot be read is reported with its reason, and does not "
            "stop the others."
        ),
        epilog=(
            "exit codes: 0 every company was read; 1 at least one was not; 2 the "
            "watchlist, an option or a setting is wrong; 3 the database could not "
            "be used"
        ),
    )
    collect.add_argument(
        "--company",
        action="append",
        default=[],
        metavar="NAME",
        help="read this company only, by its name in the watchlist; may be repeated",
    )
    collect.add_argument(
        "--source",
        action="append",
        default=[],
        choices=sorted(CONNECTORS),
        metavar="CONNECTOR",
        help=(
            "read only the companies of this connector "
            f"({', '.join(sorted(CONNECTORS))}); may be repeated"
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
    """The address of the database, as the environment gives it; None, with a word on
    the error output, when it does not.
    """
    url: SecretStr | None = read_settings().tokens.database_url
    if url is None:
        variable: str = TOKEN_VARIABLES["database_url"]
        complain(about=f"{variable} is not set: it is the address of the database")
        return None
    return url.get_secret_value()


def migrate() -> int:
    """Apply the migrations the database does not have, and say which."""
    url: str | None = database_url()
    if url is None:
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


def chosen(
    *, watchlist: Watchlist, names: Sequence[str], connectors: Sequence[str]
) -> list[Company]:
    """The companies of the watchlist a run reads: all of them, or those the options
    name, in the order of the watchlist.

    Raises NotWatchedError for a name the watchlist does not have, and when no
    company is left to read.
    """
    known: dict[str, Company] = {
        company.name.casefold(): company for company in watchlist.companies
    }
    for name in names:
        if name.casefold() not in known:
            raise NotWatchedError(f"the watchlist has no company named {name}")
    wanted: set[str] = {name.casefold() for name in names}
    companies: list[Company] = [
        company
        for company in watchlist.companies
        if (not wanted or company.name.casefold() in wanted)
        and (not connectors or company.connector in connectors)
    ]
    if not companies:
        raise NotWatchedError(
            "no company of the watchlist is left to read with these options"
        )
    return companies


def collect(*, names: Sequence[str], connectors: Sequence[str]) -> int:
    """Read the companies of the watchlist, keep their postings, print what changed."""
    try:
        companies: list[Company] = chosen(
            watchlist=read_settings().watchlist(), names=names, connectors=connectors
        )
    except SettingsError as error:
        # one line per problem, as the file and the line: an editor can jump to it
        for line in error.lines():
            sys.stderr.write(f"{line}\n")
        return ASKED_WRONG
    except NotWatchedError as error:
        complain(about=str(error))
        return ASKED_WRONG
    url: str | None = database_url()
    if url is None:
        return ASKED_WRONG
    try:
        # one store and one client for the whole run: the client is what keeps the
        # pause between two requests to one host
        with PostgresStore.open(url=url) as store, HttpClient() as client:
            sources: dict[str, Source] = {
                name: CONNECTORS[name](client=client)
                for name in sorted({company.connector for company in companies})
            }
            collected: Collected = collect_postings(
                companies=companies, sources=sources, store=store, now=utc_now
            )
    except StoreError as error:
        complain(about=error.reason)
        return NO_DATABASE
    for line in summary(collected=collected):
        say(line)
    if collected.not_closed is not None:
        complain(about=collected.not_closed)
    if collected.store_failed:
        return NO_DATABASE
    return NOT_ALL_READ if collected.unread else DONE


def moment(at: datetime) -> str:
    """A moment, as the summary writes it: to the minute, in UTC."""
    return at.astimezone(tz=UTC).strftime("%Y-%m-%d %H:%M UTC")


def summary(*, collected: Collected) -> list[str]:
    """What a run did, one line per company: the figures of its answer, or why it was
    not read. A line under a company says what a person should look at.
    """
    outcomes: tuple[Outcome, ...] = collected.outcomes
    totals: list[int] = [
        sum(getattr(outcome.figures, name) for outcome in outcomes if outcome.figures)
        for name in FIGURES
    ]
    name_width: int = max(
        len("company"), *(len(outcome.company.name) for outcome in outcomes)
    )
    connector_width: int = max(
        len("connector"), *(len(outcome.company.connector) for outcome in outcomes)
    )
    widths: list[int] = [
        max(len(name), len(str(total)))
        for name, total in zip(FIGURES, totals, strict=True)
    ]

    def start(name: str, connector: str) -> str:
        return f"{name:<{name_width}}{GAP}{connector:<{connector_width}}{GAP}"

    def cells(values: Sequence[object]) -> str:
        return GAP.join(
            f"{value!s:>{width}}" for value, width in zip(values, widths, strict=True)
        )

    read: int = len(outcomes) - len(collected.unread)
    title: str = (
        f"run {collected.run}, started {moment(at=collected.started_at)}: "
        f"{read} of {len(outcomes)} "
        f"{'company' if len(outcomes) == 1 else 'companies'} read"
    )
    lines: list[str] = [
        title,
        "",
        (start("company", "connector") + cells(values=FIGURES)).rstrip(),
    ]
    for outcome in outcomes:
        head: str = start(outcome.company.name, outcome.company.connector)
        under: str = start("", "")
        figures: Figures | None = outcome.figures
        if figures is not None:
            lines.append(
                head + cells(values=[getattr(figures, name) for name in FIGURES])
            )
            if outcome.shrank:
                lines.append(
                    f"{under}warning: {figures.gone} of the {figures.shown_before} "
                    "postings it showed are gone at once"
                )
            continue
        what: str = "not kept" if outcome.failed == "store" else "not read"
        lines.append(f"{head}{what}: {outcome.error}: {outcome.reason}")
        if outcome.streak is not None:
            runs: int = outcome.streak.runs
            last: datetime | None = outcome.streak.last_read_at
            lines.append(
                f"{under}not read for {runs} {'run' if runs == 1 else 'runs'} in a "
                f"row, {'last read on ' + moment(at=last) if last else 'never read'}"
            )
    lines.append((start("total", "") + cells(values=totals)).rstrip())
    return lines


def main(argv: list[str] | None = None) -> int:
    """Run the command line with these arguments, or with those of the process.

    Returns the exit code. `--version` and `--help` print and leave by themselves,
    as argparse writes them: with SystemExit.
    """
    options: argparse.ArgumentParser = parser()
    asked: argparse.Namespace = options.parse_args(args=argv)
    if asked.command == "migrate":
        return migrate()
    if asked.command == "collect":
        return collect(names=asked.company, connectors=asked.source)
    options.print_help()
    return DONE
