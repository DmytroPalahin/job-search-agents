"""The rules of a host: what its `robots.txt` asks of a program, read by RFC 9309.

A site says in this file which of its addresses a program may ask. The client reads
it before it asks an address on the site of a company (ADR-0027), and this module is
what reads it: the groups of the file, the one that speaks to the project, and
whether a path is allowed by it.

The standard library has a reader, `urllib.robotparser`. It keeps the first rule that
matches where the standard asks for the longest one, and it reads `*` and `$` as
plain characters: a file can then be read as allowing what it forbids. The standard
is short, so it is read here as it is written:

- the group that names the project is obeyed, and the group of `*` when none does;
  groups for the same name are read as one;
- the longest rule that matches a path decides, and `Allow` wins when two are as long;
- `*` stands for any characters, and a `$` at the end of a rule for the end of the
  path;
- a path no rule matches is allowed.

`Crawl-delay` is not in the standard and many files carry it: it is read too, as the
seconds the host asks for between two requests.
"""

import re

from hustleops.domain.value import Value

# the name the project goes by in a `User-agent` line: the product of its User-Agent
PRODUCT = "hustleops"
# how much of a file is read: the standard asks for 500 kibibytes at least
LIMIT: int = 500 * 1024

# a line of the file: a key, a colon, a value; what follows a `#` is a comment
LINE: re.Pattern[str] = re.compile(pattern=r"^\s*([A-Za-z-]+)\s*:\s*([^#]*)")
# the name at the start of a `User-agent` value: `ExampleBot` in `ExampleBot/1.0`
TOKEN: re.Pattern[str] = re.compile(pattern=r"[A-Za-z_-]+")
# an octet written as a percent and two digits
ESCAPE: re.Pattern[str] = re.compile(pattern=r"%([0-9A-Fa-f]{2})")
# the characters that mean themselves in an address, written as an octet or not
UNRESERVED: frozenset[str] = frozenset(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~"
)
RULES: frozenset[str] = frozenset({"allow", "disallow", "crawl-delay"})


class Rule(Value):
    """One line of a group: a path, as a pattern, that is allowed or forbidden."""

    allow: bool
    pattern: str

    def matches(self, *, path: str) -> bool:
        """Whether the pattern matches a path, from its first character on.

        The path is walked once for each character of the pattern, whatever the
        number of `*`: a file cannot make the reading slow.
        """
        # the places of the path the pattern read so far can end at
        ends: set[int] = {0}
        last: int = len(self.pattern) - 1
        for position, character in enumerate(self.pattern):
            if character == "$" and position == last:
                return len(path) in ends
            if character == "*":
                ends = set(range(min(ends), len(path) + 1))
            else:
                ends = {
                    end + 1
                    for end in ends
                    if end < len(path) and path[end] == character
                }
            if not ends:
                return False
        return True


class Rules(Value):
    """What a `robots.txt` asks of the project: the rules of its group, and the pause
    the host asks for.
    """

    rules: tuple[Rule, ...] = ()
    # the seconds its `Crawl-delay` asks for between two requests, when it has one
    delay: float | None = None

    def allows(self, *, path: str) -> bool:
        """Whether a path, with what follows its `?`, may be asked.

        The file itself may always be: it is how a program learns the rules.
        """
        asked: str = normal(text=path)
        if asked == "/robots.txt":
            return True
        found: list[Rule] = [rule for rule in self.rules if rule.matches(path=asked)]
        if not found:
            return True
        longest: int = max(len(rule.pattern) for rule in found)
        return any(rule.allow for rule in found if len(rule.pattern) == longest)


# what a host without the file asks for: nothing
NO_RULES: Rules = Rules()


def normal(*, text: str) -> str:
    """A path, or a pattern, written one way: the same address has one spelling.

    A character outside ASCII becomes its octets, each as a percent and two capital
    digits; an octet that stands for a letter, a digit or one of `-._~` becomes that
    character; every other octet keeps its percent, with capital digits.
    """

    def once(found: re.Match[str]) -> str:
        character: str = chr(int(found[1], base=16))
        return character if character in UNRESERVED else f"%{found[1].upper()}"

    octets: str = "".join(
        character
        if character.isascii()
        else "".join(f"%{octet:02X}" for octet in character.encode())
        for character in text
    )
    return ESCAPE.sub(repl=once, string=octets)


class Group:
    """The lines a file writes for one or several names, as they are read."""

    def __init__(self) -> None:
        self.names: set[str] = set()
        self.rules: list[Rule] = []
        self.delays: list[float] = []
        # whether a rule was read: the next `User-agent` line then opens a group
        self.closed: bool = False

    def take(self, *, key: str, value: str) -> None:
        """Read one rule of the group."""
        self.closed = True
        if key == "crawl-delay":
            try:
                seconds: float = float(value)
            except ValueError:
                return
            if 0 <= seconds < float("inf"):
                self.delays.append(seconds)
        elif value:
            # a rule with no path says nothing: `Disallow:` forbids nothing
            self.rules.append(Rule(allow=key == "allow", pattern=normal(text=value)))


def named(*, value: str) -> str:
    """Whom a `User-agent` line speaks to: `*` for everybody, or the name a program
    goes by, in small letters, without the version some files add to it.
    """
    if value == "*":
        return value
    name: re.Match[str] | None = TOKEN.match(string=value)
    return name[0].lower() if name else ""


def groups_of(*, text: str) -> list[Group]:
    """The groups of a file, in the order it writes them.

    A group is one or several `User-agent` lines and the rules below them. A rule
    above the first `User-agent` line belongs to nobody; a line that is neither a
    name nor a rule, a `Sitemap` for instance, is passed over and ends nothing.
    """
    groups: list[Group] = []
    for line in text.splitlines():
        found: re.Match[str] | None = LINE.match(string=line)
        if found is None:
            continue
        key: str = found[1].lower()
        value: str = found[2].strip()
        if key == "user-agent":
            if not groups or groups[-1].closed:
                groups.append(Group())
            groups[-1].names.add(named(value=value))
        elif key in RULES and groups:
            groups[-1].take(key=key, value=value)
    return groups


def rules_of(*, body: bytes, product: str = PRODUCT) -> Rules:
    """Read a `robots.txt` for a program of this name.

    The groups that name the program are obeyed together; when none does, the groups
    of `*` are; when there is none either, the file asks nothing of it. Bytes that
    are not UTF-8 are read as characters no rule is made of, and what is past the
    limit of the reader is not read.
    """
    text: str = body[:LIMIT].decode(encoding="utf-8-sig", errors="replace")
    groups: list[Group] = groups_of(text=text)
    ours: list[Group] = [group for group in groups if product.lower() in group.names]
    obeyed: list[Group] = ours or [group for group in groups if "*" in group.names]
    delays: list[float] = [delay for group in obeyed for delay in group.delays]
    return Rules(
        rules=tuple(rule for group in obeyed for rule in group.rules),
        # the longest pause a group asks for: the careful reading of two lines
        delay=max(delays, default=None),
    )
