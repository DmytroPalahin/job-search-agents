"""The settings: what is private to the person the agents work for, and where it lives.

    the tokens       the environment: a model provider, the bot, the tracker, the database
    the watchlist    a private file, watchlist.toml: the companies to watch
    the profile      a private file, profile.toml: what is wanted, refused, and done

The two files are TOML and live in `conf/local/`, which git leaves out, or in the folder
`HUSTLEOPS_CONFIG_DIR` names (ADR-0015). None of this is in the repository: it holds an
invented example of each file in `conf/example/`, and the names of the variables in
`.env.example`.

A file that cannot be used is refused whole, with every problem found in it: the file,
the line, and the reason. Nothing is read half, and nothing is guessed. A watchlist is
also held to the connectors of the package (ADR-0019): a company names one of them, and
gives the settings that one asks for. One reading says both: what the shape of the file
refuses, and what the connectors do.
"""

from collections.abc import Callable, Mapping, Sequence
import os
from pathlib import Path
import re
import tomllib
from typing import Any

from pydantic import SecretStr, ValidationError

from hustleops.adapters.sources import CONNECTORS
from hustleops.domain.profile import Profile
from hustleops.domain.value import Value
from hustleops.domain.watchlist import Company, Watchlist

# the folder of the private files, from where the command is run, unless this variable
# of the environment names another one
CONFIG_DIR: Path = Path("conf") / "local"
CONFIG_DIR_VARIABLE = "HUSTLEOPS_CONFIG_DIR"
WATCHLIST = "watchlist.toml"
PROFILE = "profile.toml"

# for each token, the variable of the environment that holds it. The key of the Claude
# API keeps the name its SDK reads; the others carry the name of the project.
TOKEN_VARIABLES: dict[str, str] = {
    "anthropic_api_key": "ANTHROPIC_API_KEY",
    "telegram_token": "HUSTLEOPS_TELEGRAM_TOKEN",
    "notion_token": "HUSTLEOPS_NOTION_TOKEN",
    "database_url": "HUSTLEOPS_DATABASE_URL",
}

# the way to a value of a file: the keys of its tables, and the position of an item
# in an array: ("companies", 2, "settings", "board")
type Keys = tuple[str | int, ...]
# a value that is refused: the way to it, and the reason
type Refusal = tuple[Keys, str]

# the two mistakes a file makes most, in the words of the project; any other refusal
# keeps the words of pydantic
REASONS: dict[str, str] = {
    "missing": "this key is missing",
    "extra_forbidden": "this key is not known here",
}

# how tomllib ends the message of a syntax error: where it stopped reading
STOPPED_AT: re.Pattern[str] = re.compile(
    pattern=r" \(at (?:line (?P<line>\d+), column (?P<column>\d+)|end of document)\)$"
)


class Problem(Value):
    """One reason a private file is refused, and where to look for it."""

    # the line of the file to look at; None when no line is at fault, as for a file
    # that does not exist or a table that is missing
    line: int | None
    # the key at fault, from the table that starts at that line: `settings.board`
    where: str
    reason: str


class SettingsError(Exception):
    """A private file cannot be used as it is.

    It prints one line per problem, as a compiler does, so that an editor can jump to
    it: `conf/local/watchlist.toml:12: connector: Field required`.
    """

    def __init__(self, *, path: Path, problems: Sequence[Problem]) -> None:
        self.path: Path = path
        self.problems: tuple[Problem, ...] = tuple(problems)
        super().__init__("\n".join(self.lines()))

    def lines(self) -> list[str]:
        """One line per problem: the file, the line, the key, the reason."""
        said: list[str] = []
        for problem in self.problems:
            parts: list[str] = [
                f"{self.path}:{problem.line}" if problem.line else str(self.path),
                problem.where,
                problem.reason,
            ]
            said.append(": ".join(part for part in parts if part))
        return said


class Tokens(Value):
    """The tokens of the services the agents speak to, read from the environment.

    Each is optional: a step asks for the one it needs. A token is never printed: it
    shows as stars in a message, a log or a traceback, and gives its value only to
    the code that asks for it by name (`get_secret_value`).
    """

    # the Claude API: extraction and the agents
    anthropic_api_key: SecretStr | None = None
    # the Telegram bot that delivers the postings
    telegram_token: SecretStr | None = None
    # the Notion integration that reads and writes the tracker of applications
    notion_token: SecretStr | None = None
    # PostgreSQL, as an address: it carries a password
    database_url: SecretStr | None = None


class Settings(Value):
    """Where the private files are, and the tokens of the environment."""

    config_dir: Path
    tokens: Tokens

    @property
    def watchlist_path(self) -> Path:
        return self.config_dir / WATCHLIST

    @property
    def profile_path(self) -> Path:
        return self.config_dir / PROFILE

    def watchlist(self) -> Watchlist:
        """Read the companies to watch, or refuse the file with its problems."""
        return read_watchlist(path=self.watchlist_path)

    def profile(self) -> Profile:
        """Read the profile, or refuse the file with its problems."""
        return read_profile(path=self.profile_path)


def read_settings(*, environment: Mapping[str, str] | None = None) -> Settings:
    """Read the settings from the environment: that of the process, unless one is given.

    A variable that is empty counts as one that is not set: a copy of `.env.example`
    that was not filled in gives no token, not an empty one.
    """
    variables: Mapping[str, str] = os.environ if environment is None else environment
    tokens: dict[str, str] = {
        name: variables[variable]
        for name, variable in TOKEN_VARIABLES.items()
        if variables.get(variable)
    }
    folder: str | None = variables.get(CONFIG_DIR_VARIABLE)
    return Settings(
        config_dir=Path(folder).expanduser() if folder else CONFIG_DIR,
        tokens=Tokens.model_validate(obj=tokens),
    )


def read_watchlist(*, path: Path) -> Watchlist:
    """Read a watchlist: the one validation for a private file and for the example.

    The file is held to the shape of a watchlist, and each company to its connector:
    the package must have one of that name, and the settings must be the ones it
    asks for.
    """
    return read_file(path=path, shape=Watchlist, also=refused_by_the_connectors)


def refused_by_the_connectors(tables: Mapping[str, Any]) -> list[Refusal]:
    """What the connectors refuse in a watchlist: a `connector` the package does not
    have, and settings that are not those of the connector a company names.

    Said when the file is read, with its line, and not at the first run, by a source
    that would answer that it knows no such company. Each company is asked about on
    its own, as the file writes it: a mistake elsewhere in the file, which its shape
    refuses, does not put off what is said here to the next reading.
    """
    written: object = tables.get("companies")
    refused: list[Refusal] = []
    for position, item in enumerate(written if isinstance(written, list) else ()):
        company: Company | None = company_of(item=item)
        if company is None:
            continue
        if company.connector not in CONNECTORS:
            known: str = ", ".join(sorted(CONNECTORS))
            refused.append(
                (
                    ("companies", position, "connector"),
                    f"the package has no connector of this name; it has {known}",
                )
            )
            continue
        try:
            CONNECTORS[company.connector].settings.model_validate(obj=company.settings)
        except ValidationError as error:
            refused.extend(
                refusals_of(error=error, under=("companies", position, "settings"))
            )
    return refused


def company_of(*, item: object) -> Company | None:
    """A company as a watchlist writes it, read by the keys a company has; None when
    these do not make a company.

    A key the watchlist does not know is left to the shape of the file, which refuses
    it: the company is held to its connector all the same. A company whose own name,
    connector or settings cannot be read has nothing a connector could be asked
    about: the shape says why, and nothing is said twice.
    """
    if not isinstance(item, dict):
        return None
    known: dict[str, Any] = {
        key: value for key, value in item.items() if key in Company.model_fields
    }
    try:
        return Company.model_validate(obj=known)
    except ValidationError:
        return None


def read_profile(*, path: Path) -> Profile:
    """Read a profile: the one validation for a private file and for the example."""
    return read_file(path=path, shape=Profile)


def read_file[Shape: Value](
    *,
    path: Path,
    shape: type[Shape],
    also: Callable[[Mapping[str, Any]], Sequence[Refusal]] | None = None,
) -> Shape:
    """Read a TOML file into its typed object, or raise a SettingsError that lists
    every problem of the file.

    `also` is asked what else it refuses in the tables of the file: a rule the typed
    object cannot hold by itself. It is asked whether or not the file has its shape,
    so that one reading lists what both refuse.
    """
    try:
        text: str = path.read_text(encoding="utf-8")
    except FileNotFoundError as error:
        missing: Problem = Problem(
            line=None,
            where="",
            reason="there is no such file; conf/example/ holds one to start from",
        )
        raise SettingsError(path=path, problems=[missing]) from error
    except (OSError, UnicodeDecodeError) as error:
        unread: Problem = Problem(
            line=None, where="", reason=f"cannot be read: {error}"
        )
        raise SettingsError(path=path, problems=[unread]) from error

    try:
        tables: dict[str, Any] = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise SettingsError(
            path=path, problems=[syntax_problem(error=error, text=text)]
        ) from error

    refusals: list[Refusal] = []
    read: Shape | None = None
    # what pydantic raised for the shape of the file, kept as the cause of the refusal
    cause: ValidationError | None = None
    try:
        read = shape.model_validate(obj=tables)
    except ValidationError as error:
        cause = error
        refusals.extend(refusals_of(error=error))
    if also is not None:
        refusals.extend(also(tables))
    if read is None or refusals:
        raise SettingsError(
            path=path, problems=problems_of(refusals=refusals, text=text)
        ) from cause
    return read


def refusals_of(*, error: ValidationError, under: Keys = ()) -> list[Refusal]:
    """What pydantic refused: for each value, the way to it and the reason, in the
    words of the project where it has some.

    `under` is where the validated object is written in the file, when it is not the
    whole file: the settings of the third company are under `companies`, 2, `settings`.
    """
    return [
        (
            (*under, *found["loc"], *item_of(context=found.get("ctx"))),
            REASONS.get(found["type"], found["msg"]),
        )
        for found in error.errors()
    ]


def problems_of(*, refusals: Sequence[Refusal], text: str) -> list[Problem]:
    """The problems of a file, each with its line, in the order of the file."""
    lines: dict[Keys, int] = table_lines(text=text)
    problems: list[Problem] = [
        problem_of(keys=keys, reason=reason, text=text, lines=lines)
        for keys, reason in refusals
    ]
    # what is about the whole file first
    problems.sort(key=lambda problem: problem.line or 0)
    return problems


def syntax_problem(*, error: tomllib.TOMLDecodeError, text: str) -> Problem:
    """A file that is not TOML: the line where the parser stopped, and what it says.

    Every supported Python ends the message the same way, with the place; only the
    newest also gives it as numbers, so the message is what is read.
    """
    message: str = str(error)
    stopped: re.Match[str] | None = STOPPED_AT.search(string=message)
    if stopped is None:
        return Problem(line=None, where="", reason=message)
    reason: str = message[: stopped.start()]
    if stopped["line"] is None:  # the document ended inside a string or a table
        last: int = max(len(text.splitlines()), 1)
        return Problem(line=last, where="", reason=f"{reason}, at the end of the file")
    return Problem(
        line=int(stopped["line"]),
        where="",
        reason=f"{reason}, at column {stopped['column']}",
    )


def item_of(*, context: Mapping[str, Any] | None) -> tuple[int, ...]:
    """The item an error is about, when it is about one item of a list.

    A rule that holds between the items of a list, such as a name written twice, is
    checked on the whole list: its error says which item is at fault in its context.
    """
    if context is None or "item" not in context:
        return ()
    return (int(context["item"]),)


def problem_of(
    *, keys: Keys, reason: str, text: str, lines: Mapping[Keys, int]
) -> Problem:
    """Where a value that was refused is written: its line, and its key from there.

    The line is that of the key when the file writes it, and otherwise that of the
    table the key belongs to: a key that is missing has no line of its own. A value
    of the first table of the file, which has no heading, is looked for from the top.
    """
    table: Keys = next(
        (keys[:size] for size in range(len(keys), 0, -1) if keys[:size] in lines), ()
    )
    inside: Keys = keys[len(table) :]
    first: int = lines.get(table, 0)
    line: int | None = first or None
    if inside and isinstance(inside[0], str):
        after: list[int] = [number for number in lines.values() if number > first]
        written: int | None = key_line(
            key=inside[0], text=text, first=first, last=min(after, default=None)
        )
        line = written or line
    return Problem(line=line, where=where_of(keys=inside), reason=reason)


def where_of(*, keys: Keys) -> str:
    """The way to a value as a person reads it: `settings.board`, `wants, item 2`."""
    said: str = ""
    for key in keys:
        if isinstance(key, int):
            said += f", item {key + 1}" if said else f"item {key + 1}"
        else:
            said += f".{key}" if said else key
    return said


def key_line(*, key: str, text: str, first: int, last: int | None) -> int | None:
    """The line that writes a key, between the heading of its table and the next one."""
    written: re.Pattern[str] = re.compile(pattern=rf"\s*{re.escape(key)}\s*[=.]")
    lines: list[str] = text.splitlines()
    for number in range(first + 1, last or len(lines) + 1):
        if written.match(string=lines[number - 1]) and stands_alone(
            lines=lines[: number - 1]
        ):
            return number
    return None


def table_lines(*, text: str) -> dict[Keys, int]:
    """The line where each table of a TOML document starts, by the keys that lead to it.

    `[[companies]]` written for the third time is `("companies", 2)`, and a table
    `[companies.settings]` below it `("companies", 2, "settings")`: the same keys a
    validation error names. tomllib reads a document without keeping its lines, so
    the headings are found again here.
    """
    lines: list[str] = text.splitlines()
    found: dict[Keys, int] = {}
    # for an array of tables, the position of the table written last
    last: dict[Keys, int] = {}
    for number, line in enumerate(lines, start=1):
        heading: tuple[tuple[str, ...], bool] | None = heading_of(line=line)
        if heading is None or not stands_alone(lines=lines[: number - 1]):
            continue
        names, one_more = heading
        keys: Keys = ()
        for depth, name in enumerate(names, start=1):
            keys = (*keys, name)
            if one_more and depth == len(names):
                last[keys] = last.get(keys, -1) + 1
            if keys in last:
                keys = (*keys, last[keys])
        found[keys] = number
    return found


def heading_of(*, line: str) -> tuple[tuple[str, ...], bool] | None:
    """The table a line opens: its keys, and whether it is one more table of an array
    (`[[companies]]`). None for a line that opens no table.

    The line is given to tomllib alone: a heading read that way is a document with one
    empty table, at the end of one key per level, quoted keys and comments included.
    """
    if not line.lstrip().startswith("["):
        return None
    try:
        opened: Any = tomllib.loads(line)
    except tomllib.TOMLDecodeError:
        return None
    names: list[str] = []
    while isinstance(opened, dict) and opened:
        name, opened = next(iter(opened.items()))
        names.append(name)
    return tuple(names), isinstance(opened, list)


def stands_alone(*, lines: Sequence[str]) -> bool:
    """Whether the lines above a line are a whole document, so that the line starts
    something new.

    A line that looks like a heading or a key in the middle of a string or of an array
    written over several lines is neither: what stands above it then ends halfway.
    """
    try:
        tomllib.loads("\n".join(lines))
    except tomllib.TOMLDecodeError:
        return False
    return True
