"""A connection to PostgreSQL, opened from the address the settings hold.

The address carries a password. A driver quotes the address it could not read in its
error, so nothing the driver says about an address is repeated: a StoreError names
what went wrong without it.
"""

from typing import Any
from urllib.parse import SplitResult, urlsplit

import psycopg

from hustleops.domain.errors import StoreUnavailableError

type Connection = psycopg.Connection[tuple[Any, ...]]

# the two ways PostgreSQL writes the scheme of an address
SCHEMES: frozenset[str] = frozenset({"postgresql", "postgres"})
# how long a server is waited for, in seconds, when the address does not say
CONNECT_TIMEOUT = 10
# what stands in a message where a password was
HIDDEN = "***"


def without_password(*, text: str, url: str) -> str:
    """A message of the driver, with the password of the address taken out of it."""
    try:
        password: str | None = urlsplit(url=url).password
    except ValueError:
        return HIDDEN
    return text.replace(password, HIDDEN) if password else text


def connect(*, url: str) -> Connection:
    """Open a connection to the database at this address.

    The connection commits each statement by itself: whoever uses it opens a
    transaction around what must hold together. Its clock is UTC, so that a moment
    read back does not depend on the settings of the server.
    """
    try:
        parts: SplitResult = urlsplit(url=url)
    except ValueError:
        parts = urlsplit(url="")
    if parts.scheme not in SCHEMES or not parts.hostname:
        raise StoreUnavailableError(
            reason=(
                "the address of the database is not one: it is written "
                "postgresql://<user>:<password>@<host>:<port>/<database>"
            )
        )
    try:
        connection: Connection = psycopg.connect(
            conninfo=url,
            autocommit=True,
            connect_timeout=CONNECT_TIMEOUT,
            options="-c timezone=UTC",
        )
    except psycopg.OperationalError as error:
        said: str = " ".join(str(error).split())
        raise StoreUnavailableError(
            reason=f"the database cannot be reached: {without_password(text=said, url=url)}"
        ) from None
    except psycopg.Error:
        # the driver could not read the address, and quotes it in its message
        raise StoreUnavailableError(
            reason="the address of the database is not one PostgreSQL understands"
        ) from None
    return connection
