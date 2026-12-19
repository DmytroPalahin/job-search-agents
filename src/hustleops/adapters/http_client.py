"""One HTTP client for every connector: it asks a source the way a guest would.

A connector gives it an address and gets back what the source answered. In between,
the client keeps the manners every source is owed (ADR-0007, ADR-0017):

- it says who is asking: the project, its version and its address, and nothing of the
  person who runs it;
- it waits a limited time for an answer;
- it asks again a few times, each time after a longer wait, when no answer came, when
  the server of the source failed or when the source said it was asked too often;
- it obeys the `Retry-After` of a source up to a minute, and gives up at once when the
  source asks for more;
- it leaves a second between an answer of a host and the next request to that host;
- it reads the `robots.txt` of the site of a company before it asks an address
  there, and does not ask what the file forbids (ADR-0027).

It speaks through httpx2 (ADR-0016), which stays inside this module: a connector gets
an `Answer` or an `HttpError`, never an object or an error of httpx2.
"""

from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from importlib.metadata import PackageMetadata, metadata
import json
import time
from types import TracebackType
from typing import Self
from urllib.parse import urljoin

import httpx2
from pydantic import JsonValue

from hustleops.adapters.robots import NO_RULES, Rules, rules_of
from hustleops.domain.value import Value

# seconds to reach a source, then seconds to wait for each piece of its answer
CONNECT_TIMEOUT: float = 5.0
ANSWER_TIMEOUT: float = 30.0
# a request is made again this many times at most: the first time after FIRST_WAIT
# seconds, each next time after twice as long (1, 2, 4)
RETRIES: int = 3
FIRST_WAIT: float = 1.0
# the longest `Retry-After` that is waited for: a source that asks for more is left
# alone until the next run
LONGEST_WAIT: float = 60.0
# seconds between an answer of a host and the next request to that host
PAUSE: float = 1.0

# what an address must start with to be asked for
SCHEMES: frozenset[str] = frozenset({"http", "https"})
# the statuses that say "come back later": asked too often, and an error of the server
TOO_MANY_REQUESTS: int = 429
SERVER_ERRORS: range = range(500, 600)
# the statuses of an answer that was given, and of an address that moved
SUCCESSES: range = range(200, 300)
REDIRECTS: frozenset[int] = frozenset({301, 302, 303, 307, 308})
# a `robots.txt` that moved is looked for where it moved to, this many times at most
# (RFC 9309)
MOVES: int = 5


def user_agent() -> str:
    """What the client says of itself: the project, its version and its address.

    The three are read from the metadata of the installed package, which
    pyproject.toml alone writes. Nothing here names the person who runs the program:
    no name, no mail address.
    """
    about: PackageMetadata = metadata(distribution_name="hustleops")
    addresses: dict[str, str] = {}
    for entry in about.get_all(name="Project-URL") or []:
        label, _, address = str(entry).partition(", ")
        addresses[label] = address
    return f"{about['Name']}/{about['Version']} (+{addresses['Repository']})"


USER_AGENT: str = user_agent()


class Answer(Value):
    """What a source answered, once the client has stopped asking.

    Any status the client does not ask again for is an answer, a 404 or a 403 as much
    as a 200: what it means belongs to the connector, which knows the source.
    """

    status: int
    body: bytes
    # where a source says the address moved to, as it wrote it: the client does not
    # go there
    location: str | None = None

    def as_json(self) -> JsonValue:
        """The body, read as JSON.

        A body that is not JSON raises a ValueError: what follows is, again, a matter
        for the connector.
        """
        return json.loads(self.body)


class Setback(Value):
    """Why a request brought no answer to return, and what the source asked for."""

    reason: str
    # the source said it was asked too often, which is not the same as a source that
    # is down
    too_often: bool = False
    # the seconds its `Retry-After` asks to wait, when it sent one that can be read
    wait: float | None = None

    @property
    def asks_too_long(self) -> bool:
        """Whether the source asks to wait longer than the client waits."""
        return self.wait is not None and self.wait > LONGEST_WAIT


class HttpError(Exception):
    """The client stopped asking for an address, and has no answer to return.

    It is never raised as such: each reason is a class below. It names the address,
    without what followed the `?`, and the reason.
    """

    def __init__(self, *, url: str, reason: str) -> None:
        super().__init__(f"{url}: {reason}")
        self.url: str = url
        self.reason: str = reason


class NoAnswerError(HttpError):
    """No answer came, or only errors of the server, as many times as the client
    asks.

    The source is down, slow or out of reach: the next run asks again.
    """


class AskedTooOftenError(HttpError):
    """The source says it is asked too often, and the waits of the client did not
    change that, or the wait it asks for is longer than the client waits.

    A connector stops there and does not insist (ADR-0007).
    """


class NotAllowedError(HttpError):
    """The `robots.txt` of the host forbids the address, or asks for more time between
    two requests than the client waits: the address is not asked.

    The site said no before the question: a connector stops there (ADR-0027).
    """


def wait_asked(*, value: str | None, now: datetime) -> float | None:
    """The seconds a source asks to wait, from its `Retry-After`.

    The header holds a number of seconds or a date (RFC 9110). None when the source
    sent no such header, or one that cannot be read: the client then waits as long as
    it would have by itself.
    """
    if value is None:
        return None
    text: str = value.strip()
    if text.isascii() and text.isdigit():
        return float(text)
    try:
        date: datetime = parsedate_to_datetime(text)
    except ValueError:
        return None
    if date.tzinfo is None:
        # a date of HTTP is in GMT, also when it does not say so
        date = date.replace(tzinfo=UTC)
    return max(0.0, (date - now).total_seconds())


def given_up(*, setback: Setback, url: str, tries: int) -> HttpError:
    """The error of a request the client stops asking for."""
    kind: type[HttpError] = AskedTooOftenError if setback.too_often else NoAnswerError
    if setback.asks_too_long:
        return kind(
            url=url,
            reason=(
                f"{setback.reason}, and asks to wait {setback.wait:g} seconds: "
                f"more than the {LONGEST_WAIT:g} the client waits"
            ),
        )
    return kind(url=url, reason=f"{setback.reason}, asked {tries} times")


def utc_now() -> datetime:
    """The time it is, in UTC."""
    return datetime.now(tz=UTC)


def shown_of(*, request: httpx2.Request) -> str:
    """The address of a request as an error shows it: without what follows its `?`."""
    return str(request.url.copy_with(query=None))


class HttpClient:
    """The client the connectors share: one for a run, so that it knows when each
    host was last asked.

    It is made for a run that reads its sources one after the other (ADR-0013): two
    threads must not share it. A test gives it a transport that answers from a
    script, and a clock and a sleep of its own, so that no test waits or calls the
    network.
    """

    def __init__(
        self,
        *,
        transport: httpx2.BaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        now: Callable[[], datetime] = utc_now,
    ) -> None:
        self._client: httpx2.Client = httpx2.Client(
            headers={"User-Agent": USER_AGENT},
            timeout=httpx2.Timeout(timeout=ANSWER_TIMEOUT, connect=CONNECT_TIMEOUT),
            # an address that moved is a connector to repair: following it would lead
            # to a host nobody chose to read
            follow_redirects=False,
            transport=transport,
        )
        self._clock: Callable[[], float] = clock
        self._sleep: Callable[[float], None] = sleep
        self._now: Callable[[], datetime] = now
        # for a host, when its last answer came, or when the wait for it ended
        self._heard_at: dict[str, float] = {}
        # for a host whose `robots.txt` asks for more than the pause of the client,
        # the seconds it asks for between two requests
        self._pauses: dict[str, float] = {}
        # for a site, by its scheme and its host, the rules of its `robots.txt`
        self._rules: dict[str, Rules] = {}

    def get(
        self,
        *,
        url: str,
        params: Mapping[str, str] | None = None,
        on_a_site: bool = False,
    ) -> Answer:
        """Ask for an address and return what the source answered.

        The request is made again, after a wait, when no answer came in time, when the
        connection failed, when the server of the source failed (5xx) or when the
        source said it was asked too often (429). Any other status is returned as it
        is. When the client stops asking it raises NoAnswerError or
        AskedTooOftenError; an address that is not one is a ValueError.

        `on_a_site` says that the address is on the site of a company, and not on the
        host a source documents for programs: the `robots.txt` of the host is read
        first, once for a run, and an address it forbids is not asked but raises
        NotAllowedError.
        """
        request: httpx2.Request = self._request(url=url, params=params)
        if on_a_site:
            self._obey(request=request)
        return self._answer(request=request)

    def _answer(self, *, request: httpx2.Request) -> Answer:
        """Ask until the source gives an answer to return, or until the client stops
        asking.
        """
        shown: str = shown_of(request=request)
        retries: int = 0
        while True:
            outcome: Answer | Setback = self._ask(request=request)
            if isinstance(outcome, Answer):
                return outcome
            if retries == RETRIES or outcome.asks_too_long:
                raise given_up(setback=outcome, url=shown, tries=retries + 1)
            self._sleep(max(FIRST_WAIT * 2**retries, outcome.wait or 0.0))
            retries += 1

    def close(self) -> None:
        """Close the connections the client kept open."""
        self._client.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def _request(self, *, url: str, params: Mapping[str, str] | None) -> httpx2.Request:
        """The request for an address, which must be a whole one, in http or https.

        Anything else is a mistake of the connector and not an answer of a source: it
        is said at once, as a ValueError.
        """
        try:
            request: httpx2.Request = self._client.build_request(
                method="GET", url=url, params=params
            )
        except httpx2.InvalidURL as error:
            raise ValueError(f"{url!r} is not an address") from error
        if request.url.scheme not in SCHEMES or not request.url.host:
            raise ValueError(f"{url!r} is not an address in http or https")
        return request

    def _obey(self, *, request: httpx2.Request) -> None:
        """Hold a request to the rules of its site: raise NotAllowedError for an
        address its `robots.txt` forbids, and keep the pause the file asks for.
        """
        site: str = f"{request.url.scheme}://{request.url.netloc.decode()}"
        if site not in self._rules:
            self._rules[site] = self._rules_of(site=site)
        rules: Rules = self._rules[site]
        shown: str = shown_of(request=request)
        if rules.delay is not None and rules.delay > LONGEST_WAIT:
            raise NotAllowedError(
                url=shown,
                reason=(
                    f"the robots.txt of the host asks for {rules.delay:g} seconds "
                    f"between two requests: more than the {LONGEST_WAIT:g} the "
                    "client waits"
                ),
            )
        if rules.delay is not None and rules.delay > PAUSE:
            self._pauses[request.url.host] = rules.delay
        if not rules.allows(path=request.url.raw_path.decode()):
            raise NotAllowedError(
                url=shown, reason="the robots.txt of the host forbids this address"
            )

    def _rules_of(self, *, site: str) -> Rules:
        """Read the `robots.txt` of a site, as RFC 9309 says to.

        A file that is there is read. One that moved is looked for where it moved to,
        five times at most. A site without the file, or whose file moved once too
        often or to nowhere, asks nothing. A site that does not answer for its file
        is not asked anything else: the error says that the file was not read.
        """
        address: str = f"{site}/robots.txt"
        for _ in range(MOVES + 1):
            try:
                request: httpx2.Request = self._request(url=address, params=None)
            except ValueError:
                # it moved to what is not an address of the web
                return NO_RULES
            try:
                answer: Answer = self._answer(request=request)
            except HttpError as error:
                raise type(error)(
                    url=error.url,
                    reason=f"the robots.txt of the host was not read: {error.reason}",
                ) from error
            if answer.status in SUCCESSES:
                return rules_of(body=answer.body)
            if answer.status not in REDIRECTS or answer.location is None:
                return NO_RULES
            try:
                # where it moved to, which a source may write from its own address
                address = urljoin(base=address, url=answer.location)
            except ValueError:
                return NO_RULES
        return NO_RULES

    def _ask(self, *, request: httpx2.Request) -> Answer | Setback:
        """Send a request once, after the pause its host is owed."""
        host: str = request.url.host
        self._keep_the_pause(host=host)
        try:
            response: httpx2.Response = self._client.send(request=request)
        except httpx2.TimeoutException:
            return Setback(reason="the source did not answer in time")
        except httpx2.RequestError as error:
            return Setback(
                reason=f"the request failed ({type(error).__name__}: {error})"
            )
        finally:
            self._heard_at[host] = self._clock()
        status: int = response.status_code
        if status != TOO_MANY_REQUESTS and status not in SERVER_ERRORS:
            return Answer(
                status=status,
                body=response.content,
                location=response.headers.get("Location"),
            )
        return Setback(
            reason=f"the source answered {status}",
            too_often=status == TOO_MANY_REQUESTS,
            wait=wait_asked(value=response.headers.get("Retry-After"), now=self._now()),
        )

    def _keep_the_pause(self, *, host: str) -> None:
        """Wait until a second has passed since this host was last heard, or the
        seconds its `robots.txt` asks for.
        """
        heard: float | None = self._heard_at.get(host)
        if heard is None:
            return
        left: float = self._pauses.get(host, PAUSE) - (self._clock() - heard)
        if left > 0:
            self._sleep(left)
