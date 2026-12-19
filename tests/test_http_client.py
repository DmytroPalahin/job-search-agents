"""The HTTP client of the connectors: its manners, on a source that answers from a
script.

Every connector reads its source through this client, so what it owes a source is
checked once, here: who it says it is, how long it waits, when it asks again and when
it stops. The source is a script and the clock is the test's own: nothing here calls
the network, and nothing waits.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
import itertools
import re
import socket
import tomllib
from typing import Any

import httpx2
import pytest

from hustleops import __version__
from hustleops.adapters import http_client
from hustleops.adapters.http_client import (
    USER_AGENT,
    Answer,
    AskedTooOftenError,
    HttpClient,
    HttpError,
    NoAnswerError,
    NotAllowedError,
    wait_asked,
)
from tests.conftest import NetworkCalledError
from tests.fakes import Clock, Reply, Routes, a_client, a_client_on
from tools import ROOT

BOARD = "https://boards.source.example/v1/boards/acme-robotics-example/jobs"
OTHER_HOST = "https://api.other.example/postings/acme-robotics-example"
# the career site of an invented company, the feed of its postings and its rules
SITE = "https://careers.acme-robotics.example"
FEED = f"{SITE}/jobs.rss"
RULES = f"{SITE}/robots.txt"
OTHER_SITE = "https://jobs.globex-analytics.example"
NOON: datetime = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)


def project() -> dict[str, Any]:
    """The `[project]` table of pyproject.toml."""
    with (ROOT / "pyproject.toml").open(mode="rb") as file:
        return tomllib.load(file)["project"]


# who is asking


def test_a_request_names_the_project_its_version_and_its_address() -> None:
    client, script, _ = a_client(Reply())
    client.get(url=BOARD)
    repository: str = project()["urls"]["Repository"]
    assert script.requests[0].headers["User-Agent"] == (
        f"hustleops/{__version__} (+{repository})"
    )
    assert script.requests[0].headers["User-Agent"] == USER_AGENT


def test_the_user_agent_holds_no_mail_address_and_no_name_of_a_person() -> None:
    assert re.fullmatch(
        pattern=r"hustleops/\S+ \(\+https://github\.com/\S+\)", string=USER_AGENT
    )
    assert "@" not in USER_AGENT
    for author in project()["authors"]:
        assert author["name"] not in USER_AGENT


# what comes back


def test_an_answer_carries_the_status_and_the_body_of_the_source() -> None:
    client, script, clock = a_client(Reply(body=b'{"jobs": []}'))
    answer: Answer = client.get(url=BOARD)
    assert answer == Answer(status=200, body=b'{"jobs": []}')
    assert answer.as_json() == {"jobs": []}
    assert len(script.requests) == 1
    assert script.requests[0].method == "GET"
    assert clock.waits == []


def test_the_parameters_are_written_into_the_address() -> None:
    client, script, _ = a_client(Reply())
    client.get(url=BOARD, params={"content": "true"})
    assert str(script.requests[0].url) == f"{BOARD}?content=true"


@pytest.mark.parametrize(argnames="status", argvalues=[301, 400, 401, 403, 404, 410])
def test_a_status_that_is_not_come_back_later_is_an_answer_asked_for_once(
    status: int,
) -> None:
    """What a 404 or a 403 means belongs to the connector, which knows the source."""
    client, script, clock = a_client(Reply(status=status, body=b"no"))
    assert client.get(url=BOARD) == Answer(status=status, body=b"no")
    assert len(script.requests) == 1
    assert clock.waits == []


def test_a_redirect_is_not_followed() -> None:
    client, script, _ = a_client(
        Reply(status=301, headers={"Location": OTHER_HOST}), Reply()
    )
    assert client.get(url=BOARD).status == 301
    assert [str(request.url) for request in script.requests] == [BOARD]


@pytest.mark.parametrize(
    argnames="body", argvalues=[b"", b"<html>Not here</html>", b"\xff\xfe\xfd"]
)
def test_a_body_that_is_not_json_is_a_value_error(body: bytes) -> None:
    answer: Answer = Answer(status=200, body=body)
    with pytest.raises(ValueError, match=r".+"):
        answer.as_json()


# asking again


def test_an_error_of_the_server_is_asked_again_after_a_wait() -> None:
    client, script, clock = a_client(
        Reply(status=503), Reply(status=502), Reply(body=b"[]")
    )
    assert client.get(url=BOARD) == Answer(status=200, body=b"[]")
    assert len(script.requests) == 3
    assert clock.waits == [1.0, 2.0]


def test_the_wait_doubles_and_the_client_stops_after_three_retries() -> None:
    client, script, clock = a_client(Reply(status=500))
    with pytest.raises(NoAnswerError) as raised:
        client.get(url=BOARD, params={"content": "true"})
    assert len(script.requests) == 4
    assert clock.waits == [1.0, 2.0, 4.0]
    assert raised.value.reason == "the source answered 500, asked 4 times"
    # the address is named without what followed the `?`
    assert raised.value.url == BOARD
    assert str(raised.value) == f"{BOARD}: the source answered 500, asked 4 times"


def test_the_manners_are_the_ones_that_were_decided() -> None:
    """A number that moves here is a decision that changes: ADR-0017 goes with it."""
    assert http_client.CONNECT_TIMEOUT == 5.0
    assert http_client.ANSWER_TIMEOUT == 30.0
    assert http_client.RETRIES == 3
    assert http_client.FIRST_WAIT == 1.0
    assert http_client.LONGEST_WAIT == 60.0
    assert http_client.PAUSE == 1.0


# a refusal that is waited for


def test_a_source_that_says_when_to_come_back_is_waited_for() -> None:
    client, script, clock = a_client(
        Reply(status=429, headers={"Retry-After": "7"}), Reply(body=b"[]")
    )
    assert client.get(url=BOARD) == Answer(status=200, body=b"[]")
    assert len(script.requests) == 2
    assert clock.waits == [7.0]


def test_a_date_to_come_back_at_is_waited_for() -> None:
    clock: Clock = Clock()
    later: str = format_datetime(dt=clock.now() + timedelta(seconds=20), usegmt=True)
    client, script, clock = a_client(
        Reply(status=503, headers={"Retry-After": later}), Reply()
    )
    client.get(url=BOARD)
    assert len(script.requests) == 2
    assert clock.waits == [20.0]


def test_a_wait_of_a_minute_is_still_waited_for() -> None:
    client, _, clock = a_client(
        Reply(status=429, headers={"Retry-After": "60"}), Reply()
    )
    client.get(url=BOARD)
    assert clock.waits == [60.0]


@pytest.mark.parametrize(
    argnames="asked", argvalues=["0", "soon", "-5", "Wed, 21 Oct 2015 07:28:00 GMT"]
)
def test_the_wait_of_the_client_is_kept_when_the_source_asks_for_less_or_for_nothing_readable(
    asked: str,
) -> None:
    client, _, clock = a_client(
        Reply(status=429, headers={"Retry-After": asked}),
        Reply(status=429, headers={"Retry-After": asked}),
        Reply(),
    )
    client.get(url=BOARD)
    assert clock.waits == [1.0, 2.0]


def test_a_source_that_asks_for_more_than_a_minute_is_left_alone_at_once() -> None:
    client, script, clock = a_client(
        Reply(status=429, headers={"Retry-After": "3600"}), Reply()
    )
    with pytest.raises(AskedTooOftenError) as raised:
        client.get(url=BOARD)
    assert len(script.requests) == 1
    assert clock.waits == []
    assert raised.value.reason == (
        "the source answered 429, and asks to wait 3600 seconds: "
        "more than the 60 the client waits"
    )


def test_a_server_down_for_more_than_a_minute_is_not_waited_for_either() -> None:
    client, script, clock = a_client(
        Reply(status=503, headers={"Retry-After": "61"}), Reply()
    )
    with pytest.raises(NoAnswerError, match="asks to wait 61 seconds"):
        client.get(url=BOARD)
    assert len(script.requests) == 1
    assert clock.waits == []


def test_a_source_that_keeps_saying_too_often_is_left_alone() -> None:
    client, script, clock = a_client(Reply(status=429))
    with pytest.raises(AskedTooOftenError) as raised:
        client.get(url=BOARD)
    assert len(script.requests) == 4
    assert clock.waits == [1.0, 2.0, 4.0]
    assert raised.value.reason == "the source answered 429, asked 4 times"


@pytest.mark.parametrize(
    argnames=("value", "seconds"),
    argvalues=[
        (None, None),
        ("120", 120.0),
        (" 5 ", 5.0),
        ("0", 0.0),
        ("1.5", None),
        ("-5", None),
        ("٣", None),
        ("", None),
        ("tomorrow", None),
        ("Fri, 18 Dec 2026 12:00:30 GMT", 30.0),
        # a date without a zone is in GMT, as every date of HTTP
        ("Fri, 18 Dec 2026 12:00:30 -0000", 30.0),
        ("Fri, 18 Dec 2026 13:00:30 +0100", 30.0),
        # a date that has passed asks for no wait
        ("Fri, 18 Dec 2026 11:59:00 GMT", 0.0),
    ],
)
def test_a_retry_after_is_read_as_seconds_or_as_a_date(
    value: str | None, seconds: float | None
) -> None:
    assert wait_asked(value=value, now=NOON) == seconds


def test_the_hour_a_date_is_compared_with_is_in_utc() -> None:
    assert http_client.utc_now().tzinfo is UTC


# a timeout


@pytest.mark.parametrize(
    argnames="timeout",
    argvalues=[httpx2.ConnectTimeout, httpx2.ReadTimeout, httpx2.PoolTimeout],
)
def test_a_source_that_does_not_answer_in_time_is_asked_again(
    timeout: type[httpx2.TimeoutException],
) -> None:
    client, script, clock = a_client(timeout("too slow"), Reply(body=b"[]"))
    assert client.get(url=BOARD) == Answer(status=200, body=b"[]")
    assert len(script.requests) == 2
    assert clock.waits == [1.0]


def test_a_source_that_never_answers_in_time_is_given_up() -> None:
    client, script, clock = a_client(httpx2.ReadTimeout("too slow"))
    with pytest.raises(NoAnswerError) as raised:
        client.get(url=BOARD)
    assert len(script.requests) == 4
    assert clock.waits == [1.0, 2.0, 4.0]
    assert raised.value.reason == "the source did not answer in time, asked 4 times"


def test_the_client_gives_five_seconds_to_connect_and_thirty_to_answer() -> None:
    client, script, _ = a_client(Reply())
    client.get(url=BOARD)
    assert script.requests[0].extensions["timeout"] == {
        "connect": 5.0,
        "read": 30.0,
        "write": 30.0,
        "pool": 30.0,
    }


# a connection that fails


@pytest.mark.parametrize(
    argnames="failure",
    argvalues=[
        httpx2.ConnectError,
        httpx2.ReadError,
        httpx2.RemoteProtocolError,
        httpx2.ProxyError,
        httpx2.DecodingError,
        httpx2.ReadTimeout,
    ],
)
def test_no_error_of_httpx2_leaves_the_client(
    failure: type[httpx2.RequestError],
) -> None:
    client, script, clock = a_client(failure("the line went dead"))
    with pytest.raises(HttpError) as raised:
        client.get(url=BOARD)
    assert type(raised.value) is NoAnswerError
    assert not isinstance(raised.value, httpx2.HTTPError)
    assert len(script.requests) == 4
    assert clock.waits == [1.0, 2.0, 4.0]


def test_a_connection_that_failed_says_how() -> None:
    client, _, _ = a_client(httpx2.ConnectError("no route to the host"))
    with pytest.raises(NoAnswerError) as raised:
        client.get(url=BOARD)
    assert raised.value.reason == (
        "the request failed (ConnectError: no route to the host), asked 4 times"
    )


@pytest.mark.parametrize(
    argnames="address",
    argvalues=[
        "boards/acme-robotics-example",
        "//boards.source.example/jobs",
        "ftp://boards.source.example/jobs",
        "https:///jobs",
        "https://boards.source.example/\x00",
        "",
    ],
)
def test_what_is_not_an_address_in_http_is_refused_before_anything_is_sent(
    address: str,
) -> None:
    """A mistake of a connector, not an answer of a source: a ValueError says it."""
    client, script, clock = a_client(Reply())
    with pytest.raises(ValueError, match="is not an address") as raised:
        client.get(url=address)
    assert not isinstance(raised.value, httpx2.InvalidURL)
    assert script.requests == []
    assert clock.waits == []


# a limit of requests per host


def test_two_requests_to_one_host_are_a_second_apart() -> None:
    client, script, clock = a_client(Reply())
    client.get(url=BOARD)
    client.get(url=f"{BOARD}/4012")
    client.get(url=f"{BOARD}/4013")
    assert len(script.requests) == 3
    assert clock.waits == [1.0, 1.0]


def test_the_time_that_passed_since_the_answer_counts_in_the_pause() -> None:
    client, _, clock = a_client(Reply())
    client.get(url=BOARD)
    clock.time += 0.25
    client.get(url=BOARD)
    assert clock.waits == [0.75]


def test_a_host_that_was_asked_long_ago_is_asked_at_once() -> None:
    client, _, clock = a_client(Reply())
    client.get(url=BOARD)
    clock.time += 1.0
    client.get(url=BOARD)
    assert clock.waits == []


def test_two_hosts_do_not_wait_for_each_other() -> None:
    client, script, clock = a_client(Reply())
    client.get(url=BOARD)
    client.get(url=OTHER_HOST)
    assert clock.waits == []
    client.get(url=BOARD)
    client.get(url=OTHER_HOST)
    assert clock.waits == [1.0]
    assert [request.url.host for request in script.requests] == [
        "boards.source.example",
        "api.other.example",
        "boards.source.example",
        "api.other.example",
    ]


def test_the_wait_before_a_retry_is_the_pause_of_the_host_too() -> None:
    """A retry does not wait twice: once for the source, once more for the host."""
    client, _, clock = a_client(Reply(status=503), Reply())
    client.get(url=BOARD)
    assert clock.waits == [1.0]


def test_a_host_that_failed_is_owed_its_pause_as_well() -> None:
    failed: Reply = Reply(status=500)
    client, script, clock = a_client(failed, failed, failed, failed, Reply())
    with pytest.raises(NoAnswerError):
        client.get(url=BOARD)
    assert clock.waits == [1.0, 2.0, 4.0]
    assert client.get(url=BOARD).status == 200
    assert len(script.requests) == 5
    assert clock.waits == [1.0, 2.0, 4.0, 1.0]


# the rules of a site


def rules(text: str) -> Reply:
    """The `robots.txt` a site answers with."""
    return Reply(body=text.encode())


def test_a_documented_host_is_asked_without_its_rules_being_read() -> None:
    routes: Routes = Routes({BOARD: Reply()})
    client, _ = a_client_on(routes)
    client.get(url=BOARD)
    assert routes.asked == [BOARD]


def test_the_rules_of_a_site_are_read_before_its_first_address_is_asked() -> None:
    routes: Routes = Routes(
        {RULES: rules("User-agent: *\nDisallow: /app/\n"), FEED: Reply(body=b"<rss/>")}
    )
    client, clock = a_client_on(routes)
    answer: Answer = client.get(url=FEED, on_a_site=True)
    assert answer == Answer(status=200, body=b"<rss/>")
    assert routes.asked == [RULES, FEED]
    assert routes.requests[0].method == "GET"
    assert routes.requests[0].headers["User-Agent"] == USER_AGENT
    # the site is owed its pause between its rules and its address
    assert clock.waits == [1.0]


def test_the_rules_of_a_site_are_read_once_for_a_run() -> None:
    routes: Routes = Routes({RULES: rules("")}, otherwise=Reply())
    client, _ = a_client_on(routes)
    client.get(url=FEED, on_a_site=True)
    client.get(url=FEED, params={"offset": "100"}, on_a_site=True)
    client.get(url=f"{SITE}/api/offers/", on_a_site=True)
    assert routes.asked == [
        RULES,
        FEED,
        f"{FEED}?offset=100",
        f"{SITE}/api/offers/",
    ]


def test_each_site_has_its_own_rules() -> None:
    routes: Routes = Routes(
        {
            RULES: rules("User-agent: *\nDisallow: /\n"),
            f"{OTHER_SITE}/robots.txt": rules("User-agent: *\nDisallow: /app/\n"),
            f"{OTHER_SITE}/jobs.rss": Reply(),
        }
    )
    client, _ = a_client_on(routes)
    with pytest.raises(NotAllowedError):
        client.get(url=FEED, on_a_site=True)
    assert client.get(url=f"{OTHER_SITE}/jobs.rss", on_a_site=True).status == 200
    assert routes.asked == [
        RULES,
        f"{OTHER_SITE}/robots.txt",
        f"{OTHER_SITE}/jobs.rss",
    ]


def test_the_rules_are_those_of_the_scheme_and_the_port_that_are_asked() -> None:
    routes: Routes = Routes({}, otherwise=rules(""))
    client, _ = a_client_on(routes)
    client.get(url="http://careers.acme-robotics.example:8080/jobs.rss", on_a_site=True)
    assert routes.asked == [
        "http://careers.acme-robotics.example:8080/robots.txt",
        "http://careers.acme-robotics.example:8080/jobs.rss",
    ]


def test_an_address_the_rules_forbid_is_not_asked() -> None:
    routes: Routes = Routes({RULES: rules("User-agent: *\nDisallow: /jobs.rss\n")})
    client, clock = a_client_on(routes)
    with pytest.raises(NotAllowedError) as raised:
        client.get(url=FEED, params={"offset": "100"}, on_a_site=True)
    assert isinstance(raised.value, HttpError)
    assert raised.value.url == FEED
    assert raised.value.reason == "the robots.txt of the host forbids this address"
    assert str(raised.value) == f"{FEED}: {raised.value.reason}"
    # asked again, it is refused again, and the rules are not read twice
    with pytest.raises(NotAllowedError):
        client.get(url=FEED, on_a_site=True)
    assert routes.asked == [RULES]
    assert clock.waits == []


def test_the_rules_written_for_the_project_are_the_ones_it_obeys() -> None:
    routes: Routes = Routes(
        {
            RULES: rules(
                "User-agent: *\nDisallow: /\n\nUser-agent: hustleops\nDisallow: /app/\n"
            ),
            FEED: Reply(),
        }
    )
    client, _ = a_client_on(routes)
    assert client.get(url=FEED, on_a_site=True).status == 200
    with pytest.raises(NotAllowedError):
        client.get(url=f"{SITE}/app/", on_a_site=True)


def test_the_parameters_are_part_of_what_the_rules_are_asked_about() -> None:
    routes: Routes = Routes(
        {RULES: rules("User-agent: *\nDisallow: /jobs.rss?offset=\n"), FEED: Reply()}
    )
    client, _ = a_client_on(routes)
    assert client.get(url=FEED, on_a_site=True).status == 200
    with pytest.raises(NotAllowedError):
        client.get(url=FEED, params={"offset": "100"}, on_a_site=True)
    assert routes.asked == [RULES, FEED]


@pytest.mark.parametrize(
    argnames="reply",
    argvalues=[
        Reply(status=404, body=b"<html>Not here</html>"),
        Reply(status=410),
        Reply(status=401),
        Reply(status=403, body=b"Forbidden"),
        Reply(status=200, body=b""),
        Reply(status=204, body=b""),
        Reply(status=200, body=b"<html>A page, and no rule</html>"),
    ],
    ids=[
        "no such file",
        "a file that is gone",
        "a login",
        "forbidden",
        "an empty file",
        "no content",
        "a page",
    ],
)
def test_a_site_without_rules_is_asked(reply: Reply) -> None:
    """A file the site does not have is not a refusal (RFC 9309): only a rule is."""
    routes: Routes = Routes({RULES: reply, FEED: Reply(body=b"<rss/>")})
    client, _ = a_client_on(routes)
    assert client.get(url=FEED, on_a_site=True).body == b"<rss/>"
    assert routes.asked == [RULES, FEED]


@pytest.mark.parametrize(
    argnames=("reply", "error", "reason"),
    argvalues=[
        (Reply(status=503), NoAnswerError, "the source answered 503, asked 4 times"),
        (
            httpx2.ReadTimeout("too slow"),
            NoAnswerError,
            "the source did not answer in time, asked 4 times",
        ),
        (
            Reply(status=429),
            AskedTooOftenError,
            "the source answered 429, asked 4 times",
        ),
        (
            Reply(status=429, headers={"Retry-After": "3600"}),
            AskedTooOftenError,
            (
                "the source answered 429, and asks to wait 3600 seconds: more than "
                "the 60 the client waits"
            ),
        ),
    ],
    ids=["a server that fails", "a timeout", "asked too often", "come back in an hour"],
)
def test_a_site_that_does_not_answer_for_its_rules_is_asked_nothing_else(
    reply: Reply | Exception, error: type[HttpError], reason: str
) -> None:
    """Rules that cannot be read may forbid everything (RFC 9309)."""
    routes: Routes = Routes({RULES: reply})
    client, _ = a_client_on(routes)
    with pytest.raises(error) as raised:
        client.get(url=FEED, on_a_site=True)
    assert type(raised.value) is error
    assert raised.value.url == RULES
    assert raised.value.reason == f"the robots.txt of the host was not read: {reason}"
    assert set(routes.asked) == {RULES}


def test_rules_that_were_not_read_are_asked_for_again_at_the_next_address() -> None:
    routes: Routes = Routes({RULES: Reply(status=503), FEED: Reply()})
    client, _ = a_client_on(routes)
    with pytest.raises(NoAnswerError):
        client.get(url=FEED, on_a_site=True)
    routes.replies[RULES] = rules("User-agent: *\nDisallow: /app/\n")
    assert client.get(url=FEED, on_a_site=True).status == 200
    assert routes.asked == [RULES] * 5 + [FEED]


@pytest.mark.parametrize(
    argnames=("location", "moved"),
    argvalues=[
        (
            "https://www.acme-robotics.example/robots.txt",
            "https://www.acme-robotics.example/robots.txt",
        ),
        ("/rules/robots.txt", f"{SITE}/rules/robots.txt"),
        ("robots-of-the-site.txt", f"{SITE}/robots-of-the-site.txt"),
    ],
    ids=["to another host", "to another path", "to a file beside it"],
)
@pytest.mark.parametrize(argnames="status", argvalues=[301, 302, 303, 307, 308])
def test_rules_that_moved_are_read_where_they_moved_to(
    status: int, location: str, moved: str
) -> None:
    routes: Routes = Routes(
        {
            RULES: Reply(status=status, headers={"Location": location}),
            moved: rules("User-agent: *\nDisallow: /jobs.rss\n"),
        }
    )
    client, _ = a_client_on(routes)
    with pytest.raises(NotAllowedError):
        client.get(url=FEED, on_a_site=True)
    assert routes.asked == [RULES, moved]


def moves(*, times: int) -> dict[str, Reply | Exception]:
    """Rules that move this many times before they are found, and forbid the feed."""
    places: list[str] = [RULES, *(f"{SITE}/moved/{n}/robots.txt" for n in range(times))]
    replies: dict[str, Reply | Exception] = {
        place: Reply(status=301, headers={"Location": following})
        for place, following in itertools.pairwise(places)
    }
    replies[places[-1]] = rules("User-agent: *\nDisallow: /jobs.rss\n")
    return replies


def test_rules_are_followed_through_five_moves() -> None:
    routes: Routes = Routes(moves(times=5))
    client, _ = a_client_on(routes)
    with pytest.raises(NotAllowedError):
        client.get(url=FEED, on_a_site=True)
    assert len(routes.asked) == 6


def test_rules_that_moved_a_sixth_time_are_not_looked_for_and_the_site_is_asked() -> (
    None
):
    routes: Routes = Routes(moves(times=6) | {FEED: Reply()})
    client, _ = a_client_on(routes)
    assert client.get(url=FEED, on_a_site=True).status == 200
    assert len(routes.asked) == 7
    assert routes.asked[-1] == FEED
    assert f"{SITE}/moved/5/robots.txt" not in routes.asked


@pytest.mark.parametrize(
    argnames="headers",
    argvalues=[
        {},
        {"Location": "ftp://files.acme-robotics.example/robots.txt"},
        {"Location": "mailto:nobody"},
        {"Location": "http://[not-a-host/robots.txt"},
    ],
    ids=["nowhere", "a file server", "a mailbox", "a host that is not one"],
)
def test_rules_that_moved_to_what_is_not_an_address_are_no_rules(
    headers: dict[str, str],
) -> None:
    routes: Routes = Routes({RULES: Reply(status=301, headers=headers), FEED: Reply()})
    client, _ = a_client_on(routes)
    assert client.get(url=FEED, on_a_site=True).status == 200
    assert routes.asked == [RULES, FEED]


def test_rules_that_move_to_themselves_are_no_rules_either() -> None:
    routes: Routes = Routes(
        {RULES: Reply(status=302, headers={"Location": "/robots.txt"}), FEED: Reply()}
    )
    client, _ = a_client_on(routes)
    assert client.get(url=FEED, on_a_site=True).status == 200
    assert routes.asked == [RULES] * 6 + [FEED]


def test_the_pause_a_site_asks_for_is_kept_between_its_requests() -> None:
    routes: Routes = Routes(
        {RULES: rules("User-agent: *\nCrawl-delay: 5\n")}, otherwise=Reply()
    )
    client, clock = a_client_on(routes)
    client.get(url=FEED, on_a_site=True)
    client.get(url=FEED, params={"offset": "100"}, on_a_site=True)
    assert clock.waits == [5.0, 5.0]


def test_a_site_that_asks_for_less_than_the_pause_of_the_client_gets_that_pause() -> (
    None
):
    routes: Routes = Routes(
        {RULES: rules("User-agent: *\nCrawl-delay: 0.2\n")}, otherwise=Reply()
    )
    client, clock = a_client_on(routes)
    client.get(url=FEED, on_a_site=True)
    assert clock.waits == [1.0]


def test_the_pause_a_site_asks_for_is_not_owed_to_another_host() -> None:
    routes: Routes = Routes(
        {RULES: rules("User-agent: *\nCrawl-delay: 5\n")}, otherwise=Reply()
    )
    client, clock = a_client_on(routes)
    client.get(url=FEED, on_a_site=True)
    client.get(url=BOARD)
    client.get(url=BOARD)
    assert clock.waits == [5.0, 1.0]


def test_a_site_that_asks_for_a_minute_between_requests_is_still_waited_for() -> None:
    routes: Routes = Routes(
        {RULES: rules("User-agent: *\nCrawl-delay: 60\n")}, otherwise=Reply()
    )
    client, clock = a_client_on(routes)
    assert client.get(url=FEED, on_a_site=True).status == 200
    assert clock.waits == [60.0]


def test_a_site_that_asks_for_more_than_a_minute_between_requests_is_left_alone() -> (
    None
):
    routes: Routes = Routes({RULES: rules("User-agent: *\nCrawl-delay: 61\n")})
    client, clock = a_client_on(routes)
    with pytest.raises(NotAllowedError) as raised:
        client.get(url=FEED, on_a_site=True)
    assert raised.value.url == FEED
    assert raised.value.reason == (
        "the robots.txt of the host asks for 61 seconds between two requests: "
        "more than the 60 the client waits"
    )
    assert routes.asked == [RULES]
    assert clock.waits == []


def test_an_answer_says_where_the_source_wrote_that_the_address_moved() -> None:
    client, _, _ = a_client(Reply(status=301, headers={"Location": OTHER_HOST}))
    assert client.get(url=BOARD) == Answer(status=301, body=b"{}", location=OTHER_HOST)
    here, _, _ = a_client(Reply())
    assert here.get(url=BOARD).location is None


# the connections


def test_the_client_closes_its_connections_when_the_run_is_over() -> None:
    client, _, _ = a_client(Reply())
    with client as entered:
        assert entered is client
        entered.get(url=BOARD)
    with pytest.raises(RuntimeError, match="closed"):
        client.get(url=BOARD)


# no test calls the network


def test_a_test_cannot_open_a_connection() -> None:
    with pytest.raises(NetworkCalledError, match="tried to reach the network"):
        socket.create_connection(address=("192.0.2.1", 80), timeout=1)
    with (
        socket.socket(socket.AF_INET, socket.SOCK_STREAM) as plain,
        pytest.raises(NetworkCalledError),
    ):
        plain.connect(("192.0.2.1", 80))
    with (
        socket.socket(socket.AF_INET, socket.SOCK_STREAM) as plain,
        pytest.raises(NetworkCalledError),
    ):
        plain.connect_ex(("192.0.2.1", 80))


def test_a_test_cannot_look_up_a_name() -> None:
    with pytest.raises(NetworkCalledError):
        socket.getaddrinfo("boards.source.example", 443)


def test_a_client_without_a_script_fails_the_test_and_sends_nothing() -> None:
    """The error is not one the client turns into a wait and a retry: it comes out."""
    waits: list[float] = []
    with (
        HttpClient(sleep=waits.append) as client,
        pytest.raises(NetworkCalledError),
    ):
        client.get(url="http://192.0.2.1/")
    assert waits == []
