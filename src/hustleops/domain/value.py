"""A value of the domain, and the kinds of field it is made of.

Every typed object of the package is a pydantic model (ADR-0011). What they share is
written here once, so that a posting and a line of the watchlist refuse the same
mistakes in the same words: a name that is empty, an address nobody could open.
"""

from typing import Annotated, Any
from urllib.parse import SplitResult, urlsplit

from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints
from pydantic_core import PydanticCustomError


class Value(BaseModel):
    """A typed object that is what it holds: built once, checked, never changed.

    A field it does not know is refused instead of ignored: a key written wrong in a
    private file, or a field a connector invented, must be heard about.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")


def http_address(value: str) -> str:
    """Refuse an address that does not lead to a page: only http and https do.

    A posting is untrusted text and its address ends up as a link in a message: an
    address that would run a script or open a file stops here.
    """
    parts: SplitResult = urlsplit(url=value)
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        raise ValueError("an address starts with http:// or https:// and names a host")
    return value


def at_least_one(items: tuple[Any, ...]) -> tuple[Any, ...]:
    """Refuse a list with nothing in it, once each of its items was accepted.

    It is a rule of its own and not a length of the field: pydantic counts the items
    it accepted, and a list whose only item is wrong would be refused twice, for the
    item and for being empty.
    """
    if not items:
        raise PydanticCustomError("nothing_listed", "at least one is needed")
    return items


# a word or a few that name something: a company, a title, a connector; the spaces
# around it are noise, and nothing else than a string is turned into one
Name = Annotated[
    str, StringConstraints(strict=True, strip_whitespace=True, min_length=1)
]

# prose, kept as it was written, markup and line breaks included: only a text with
# nothing to read in it is refused
Text = Annotated[str, StringConstraints(strict=True, pattern=r"\S")]

# the address of a page a person opens in a browser
Address = Annotated[
    str,
    StringConstraints(strict=True, strip_whitespace=True),
    AfterValidator(http_address),
]
