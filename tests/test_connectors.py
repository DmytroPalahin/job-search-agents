"""What every connector owes the port, checked once for each of them.

A connector reads one source, and all of them keep the same promise: the addresses its
source documents, postings in the shape of the port, and an error of the domain for
everything that goes wrong. The four cases every source has are here: a usual answer,
an empty one, a company the source does not know, a posting without a place. What is
particular to a source, the key that becomes a field, the pages of its list, is in the
tests of its connector.

The answers are invented (`tests/answers/`, ADR-0018) and the network is a script: a
`Board` of `tests/boards.py` shows the company of the example at each source.
"""

from __future__ import annotations

from collections.abc import MutableMapping
import json
import re
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from defusedxml.ElementTree import fromstring
import httpx2
import pytest

from hustleops.adapters.sources import CONNECTORS
from hustleops.adapters.sources.connector import Connector
from hustleops.domain.errors import (
    SourceError,
    SourceRefusedError,
    SourceUnavailableError,
    UnexpectedAnswerError,
    UnknownCompanyError,
)
from hustleops.domain.posting import Posting
from hustleops.domain.watchlist import Company
from hustleops.ports.source import Source
from tests.boards import BOARDS, Board, a_board, a_connector_told
from tests.fakes import ANSWERS, Reply, Routes, a_client_on, a_connector, recorded

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

NAMES: list[str] = sorted(CONNECTORS)
CASES: set[str] = {"usual", "empty", "unknown-company", "no-place"}
# the connectors that read the career site of each company, under its `robots.txt`
# (ADR-0027), and those that read a host of their source
ON_A_SITE: list[str] = [name for name in NAMES if CONNECTORS[name].on_a_site]
ON_A_HOST: list[str] = [name for name in NAMES if not CONNECTORS[name].on_a_site]
# the connectors whose source answers with JSON: Teamtailor answers with a feed
IN_JSON: list[str] = [name for name in NAMES if name != "teamtailor"]
# the connectors whose source says that it does not know a company: SmartRecruiters
# answers as it does for a company without postings
SAY_UNKNOWN: list[str] = [name for name in NAMES if name != "smartrecruiters"]
# the hosts a source writes in the addresses of its answers: each address there
# carries the name of the company. A source read on the site of the company writes
# that site, which is the setting of the example itself
HOSTS_OF_A_SOURCE: dict[str, set[str]] = {
    "ashby": {"jobs.ashbyhq.com"},
    "greenhouse": {"job-boards.greenhouse.io"},
    "lever": {"jobs.lever.co"},
    "recruitee": set(),
    "smartrecruiters": {"jobs.smartrecruiters.com", "api.smartrecruiters.com"},
    "teamtailor": set(),
}
# the hosts an answer names that are of no company: the page a posting of Greenhouse
# is edited at, the namespace of the feed of Teamtailor
OF_NO_COMPANY: dict[str, set[str]] = {
    "greenhouse": {"app.greenhouse.io"},
    "teamtailor": {"teamtailor.com"},
}


def rules_read(*, name: str) -> int:
    """How many requests a connector makes before it asks its source: one, for the
    rules of the site, when the source is read on the site of the company.
    """
    return int(CONNECTORS[name].on_a_site)


# the registry


def test_the_registry_names_the_six_connectors() -> None:
    assert NAMES == [
        "ashby",
        "greenhouse",
        "lever",
        "recruitee",
        "smartrecruiters",
        "teamtailor",
    ]
    for name, connector in CONNECTORS.items():
        assert issubclass(connector, Connector)
        assert connector.name == name


def test_the_registry_cannot_be_written_to() -> None:
    assert isinstance(CONNECTORS, MappingProxyType)
    assert not isinstance(CONNECTORS, MutableMapping)


def test_the_example_watchlist_names_connectors_the_package_has() -> None:
    """Each of them once: the example shows the settings of every connector, and
    the tests have its board at each source.
    """
    assert sorted(BOARDS) == NAMES
    for name in NAMES:
        company: Company = a_board(name).company
        assert CONNECTORS[name].settings.model_validate(obj=company.settings)


def test_only_the_sources_read_on_the_site_of_a_company_have_rules_to_read() -> None:
    assert ON_A_SITE == ["recruitee", "teamtailor"]
    for name in NAMES:
        assert (BOARDS[name].rules is not None) is CONNECTORS[name].on_a_site


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
def test_a_connector_keeps_the_port_of_a_source(name: str) -> None:
    connector, _, _ = a_connector(name, Reply())
    source: Source = connector
    assert isinstance(source, Source)
    assert source.name == name


# the answers the tests read


def test_every_connector_has_its_four_answers_and_no_other_folder_has_one() -> None:
    """One file per case. SmartRecruiters gives the text of a posting at an address
    of its own: those answers are in a folder beside the four.
    """
    folders: list[Path] = sorted(path for path in ANSWERS.iterdir() if path.is_dir())
    assert [folder.name for folder in folders] == NAMES
    for folder in folders:
        files: list[Path] = [path for path in folder.iterdir() if path.is_file()]
        assert sorted(file.stem for file in files) == sorted(CASES), folder.name
        assert {path.name for path in folder.iterdir() if path.is_dir()} == (
            {"postings"} if folder.name == "smartrecruiters" else set()
        ), folder.name
        for file in folder.rglob(pattern="*.json"):
            json.loads(file.read_bytes())
        for file in folder.rglob(pattern="*.xml"):
            fromstring(file.read_bytes())


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
def test_the_addresses_of_a_recorded_answer_name_an_invented_company(
    name: str,
) -> None:
    """What a recorded answer links to is the board of the example, or a site that
    cannot exist: no real company, and no mail address.
    """
    token: str = next(iter(a_board(name).company.settings.values()))
    # the name of the company at the source, or the first name of its site
    assert token.partition(".")[0].endswith("-example")
    files: list[Path] = sorted(
        path for path in (ANSWERS / name).rglob(pattern="*") if path.is_file()
    )
    for file in files:
        text: str = file.read_text(encoding="utf-8")
        assert "@" not in text, file.name
        for host, path in re.findall(
            pattern=r"https?://([^/\"\s]+)(/[^\"\s<&]*)?", string=text
        ):
            if host == token:
                continue
            if host in HOSTS_OF_A_SOURCE[name]:
                assert f"/{token}/" in f"{path}/", f"{file.name}: {host}{path}"
            else:
                assert host in OF_NO_COMPANY.get(name, set()) or host.endswith(
                    ".example"
                ), f"{file.name}: {host}"


# a usual answer


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
def test_a_connector_asks_the_addresses_its_source_documents_each_once(
    name: str,
) -> None:
    """The rules of the site first, for a source read on the site of the company;
    then the address of the postings, and what a source needs beside it.
    """
    board: Board = a_board(name)
    connector, routes, clock = board.connector()
    connector.postings(company=board.company)
    assert routes.asked == board.asked
    assert len(routes.asked) == rules_read(name=name) + len(board.answers())
    assert {request.method for request in routes.requests} == {"GET"}
    # they are on one host: the client lets a second pass between two of them
    assert len({request.url.host for request in routes.requests}) == 1
    assert clock.waits == [1.0] * (len(routes.asked) - 1)


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
def test_the_postings_of_a_usual_answer_have_the_shape_of_the_port(name: str) -> None:
    board: Board = a_board(name)
    postings: Sequence[Posting] = board.read()
    assert len(postings) == len(board.postings) == 2
    for posting, raw in zip(postings, board.postings, strict=True):
        assert isinstance(posting, Posting)
        assert posting.source == name
        assert posting.company == board.company.name
        assert posting.source_id == str(raw[board.identifier])
        assert posting.title == raw[board.title]
        assert posting.url == raw[board.address]
        assert posting.place
        assert posting.text.startswith("<")
        assert posting.published_at is not None
        assert posting.published_at.tzinfo is not None
        # the answer of the source for this posting, as it came
        assert posting.raw == raw
        assert re.fullmatch(pattern=r"[0-9a-f]{64}", string=posting.content_hash)
    assert len({posting.source_id for posting in postings}) == 2


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
def test_a_key_the_source_adds_is_ignored_and_kept_as_it_came(name: str) -> None:
    board: Board = a_board(name)
    before: Sequence[Posting] = board.read()
    for raw in board.postings:
        raw["a_key_of_next_year"] = board.added
    after: Sequence[Posting] = board.read()
    assert [posting.content_hash for posting in after] == [
        posting.content_hash for posting in before
    ]
    assert after[0].raw["a_key_of_next_year"] == board.added


# an empty answer


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
def test_an_empty_answer_is_no_posting_and_no_error(name: str) -> None:
    assert list(a_board(name, case="empty").read()) == []


# a company the source does not know


@pytest.mark.parametrize(argnames="name", argvalues=SAY_UNKNOWN)
def test_a_company_the_source_does_not_know_is_an_unknown_company(name: str) -> None:
    company: Company = a_board(name).company
    connector, routes, clock = a_connector_told(
        name, Reply(status=404, body=recorded(connector=name, case="unknown-company"))
    )
    with pytest.raises(UnknownCompanyError) as raised:
        connector.postings(company=company)
    assert raised.value.source == name
    assert raised.value.company == company.name
    assert raised.value.reason == "the source has no company under these settings (404)"
    # the source said no: it is not asked again
    assert len(routes.requests) == rules_read(name=name) + 1
    assert clock.waits == [1.0] * rules_read(name=name)


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
@pytest.mark.parametrize(
    argnames="settings",
    argvalues=[{}, {"somewhere": "acme-robotics-example"}, {"board": "a", "site": "b"}],
    ids=["no settings", "the settings of nobody", "the settings of two connectors"],
)
def test_settings_that_are_not_those_of_the_connector_are_refused_before_the_source_is_asked(
    name: str, settings: dict[str, str]
) -> None:
    """The watchlist is checked when it is read; a company built in code is not."""
    connector, script, _ = a_connector(name, Reply())
    company: Company = Company(name="Acme Robotics", connector=name, settings=settings)
    with pytest.raises(UnknownCompanyError) as raised:
        connector.postings(company=company)
    assert raised.value.reason.startswith(
        "its settings are not those of the connector: "
    )
    assert script.requests == []


@pytest.mark.parametrize(argnames="name", argvalues=ON_A_HOST)
def test_the_identifier_of_a_company_cannot_lead_to_another_address(name: str) -> None:
    """It is written into the address as one piece of its path, whatever it holds."""
    board: Board = a_board(name)
    key: str = next(iter(board.company.settings))
    odd: Company = Company(
        name=board.company.name,
        connector=name,
        settings={**board.company.settings, key: "../other board?x=1#y"},
    )
    connector, script, _ = a_connector(name, Reply(status=404))
    with pytest.raises(UnknownCompanyError):
        connector.postings(company=odd)
    usual_path: str = httpx2.URL(url=board.first).raw_path.decode()
    asked: httpx2.URL = script.requests[0].url
    assert asked.host == httpx2.URL(url=board.first).host
    assert asked.raw_path.decode() == usual_path.replace(
        board.company.settings[key], "..%2Fother%20board%3Fx%3D1%23y"
    )


@pytest.mark.parametrize(argnames="name", argvalues=ON_A_SITE)
@pytest.mark.parametrize(
    argnames="site",
    argvalues=[
        "https://careers.acme.example",
        "careers.acme.example/jobs",
        "careers.acme.example/../other",
        "careers.acme.example:8443",
        "careers.acme.example?x=1",
        "careers.acme.example#y",
        "somebody@careers.acme.example",
        "careers.acme.example@elsewhere.example",
        "careers.acme.example\\@elsewhere.example",
        "careers acme.example",
        "careers..acme.example",
        "-careers.acme.example",
        "careers.acme.example.",
        "localhost",
        "127.0.0.1",
        "[::1]",
        "2130706433",
    ],
)
def test_a_site_that_is_not_the_name_of_a_host_is_refused_before_anything_is_asked(
    name: str, site: str
) -> None:
    """The site of a company is a host and nothing else: what a watchlist holds
    cannot add a path, a port or a login to the address, nor name a machine by its
    number.
    """
    connector, script, _ = a_connector(name, Reply())
    company: Company = Company(
        name="Acme Robotics", connector=name, settings={"site": site}
    )
    with pytest.raises(UnknownCompanyError) as raised:
        connector.postings(company=company)
    assert raised.value.reason == (
        "its settings are not those of the connector: site: a site is named by its "
        "host alone, as careers.acme.example: no https://, no path and no port"
    )
    assert script.requests == []


@pytest.mark.parametrize(argnames="name", argvalues=ON_A_SITE)
def test_the_site_of_a_company_is_asked_in_small_letters_and_over_https(
    name: str,
) -> None:
    board: Board = a_board(name)
    site: str = board.company.settings["site"]
    shouted: Company = Company(
        name=board.company.name,
        connector=name,
        settings={"site": f"  {site.upper()} "},
    )
    connector, routes, _ = board.connector()
    assert len(connector.postings(company=shouted)) == 2
    assert routes.asked == board.asked
    assert all(address.startswith(f"https://{site}/") for address in routes.asked)


# a posting without a place


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
def test_a_posting_without_a_place_has_none_and_everything_else(name: str) -> None:
    postings: Sequence[Posting] = a_board(name, case="no-place").read()
    assert len(postings) == 1
    assert postings[0].place is None
    assert postings[0].title
    assert postings[0].text
    assert postings[0].url.startswith("https://")


# the rules of the site of a company


@pytest.mark.parametrize(argnames="name", argvalues=ON_A_SITE)
def test_a_site_whose_rules_forbid_the_address_is_not_asked_for_it(name: str) -> None:
    """A company may close its site to robots: it is refused, and said (ADR-0027)."""
    board: Board = a_board(name)
    assert board.rules is not None
    rules, _ = board.rules
    routes: Routes = Routes(
        board.replies() | {rules: Reply(body=b"User-agent: *\nDisallow: /\n")}
    )
    client, _ = a_client_on(routes)
    with pytest.raises(SourceRefusedError) as raised:
        CONNECTORS[name](client=client).postings(company=board.company)
    assert raised.value.reason == "the robots.txt of the host forbids this address"
    assert routes.asked == [rules]


@pytest.mark.parametrize(argnames="name", argvalues=ON_A_SITE)
def test_a_site_whose_rules_cannot_be_read_is_not_asked_either(name: str) -> None:
    board: Board = a_board(name)
    assert board.rules is not None
    rules, _ = board.rules
    routes: Routes = Routes(board.replies() | {rules: Reply(status=503)})
    client, _ = a_client_on(routes)
    with pytest.raises(SourceUnavailableError) as raised:
        CONNECTORS[name](client=client).postings(company=board.company)
    assert raised.value.reason == (
        "the robots.txt of the host was not read: the source answered 503, "
        "asked 4 times"
    )
    assert routes.asked == [rules] * 4


@pytest.mark.parametrize(argnames="name", argvalues=ON_A_SITE)
def test_a_site_without_rules_is_read(name: str) -> None:
    board: Board = a_board(name)
    assert board.rules is not None
    rules, _ = board.rules
    routes: Routes = Routes(board.replies() | {rules: Reply(status=404)})
    client, _ = a_client_on(routes)
    connector: Connector = CONNECTORS[name](client=client)
    assert len(connector.postings(company=board.company)) == 2


# what goes wrong ends as an error of the domain


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
@pytest.mark.parametrize(argnames="status", argvalues=[401, 403])
def test_a_source_that_asks_for_a_login_or_forbids_is_a_refusal(
    name: str, status: int
) -> None:
    connector, routes, _ = a_connector_told(
        name, Reply(status=status, body=b"Forbidden")
    )
    with pytest.raises(SourceRefusedError) as raised:
        connector.postings(company=a_board(name).company)
    assert raised.value.reason == f"the source asks for a login or forbids ({status})"
    assert len(routes.requests) == rules_read(name=name) + 1


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
def test_a_source_that_keeps_saying_too_often_is_a_refusal(name: str) -> None:
    connector, routes, clock = a_connector_told(name, Reply(status=429))
    with pytest.raises(SourceRefusedError) as raised:
        connector.postings(company=a_board(name).company)
    assert raised.value.reason == "the source answered 429, asked 4 times"
    assert len(routes.requests) == rules_read(name=name) + 4
    assert clock.waits == [1.0] * rules_read(name=name) + [1.0, 2.0, 4.0]


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
@pytest.mark.parametrize(
    argnames=("reply", "reason"),
    argvalues=[
        (Reply(status=503), "the source answered 503, asked 4 times"),
        (
            httpx2.ReadTimeout("too slow"),
            "the source did not answer in time, asked 4 times",
        ),
        (
            httpx2.ConnectError("no route"),
            "the request failed (ConnectError: no route), asked 4 times",
        ),
    ],
    ids=["a server that fails", "a timeout", "no connection"],
)
def test_a_source_that_does_not_answer_is_unavailable(
    name: str, reply: Reply | Exception, reason: str
) -> None:
    connector, routes, _ = a_connector_told(name, reply)
    with pytest.raises(SourceUnavailableError) as raised:
        connector.postings(company=a_board(name).company)
    assert raised.value.reason == reason
    assert raised.value.source == name
    assert len(routes.requests) == rules_read(name=name) + 4


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
@pytest.mark.parametrize(argnames="status", argvalues=[204, 301, 400, 410])
def test_a_status_no_connector_expects_is_an_unexpected_answer(
    name: str, status: int
) -> None:
    connector, _, _ = a_connector_told(name, Reply(status=status, body=b""))
    with pytest.raises(UnexpectedAnswerError) as raised:
        connector.postings(company=a_board(name).company)
    assert raised.value.reason == f"the source answered {status}"


@pytest.mark.parametrize(argnames="name", argvalues=IN_JSON)
@pytest.mark.parametrize(
    argnames="body", argvalues=[b"", b"<html>Maintenance</html>", b"\xff\xfe"]
)
def test_an_answer_that_is_not_json_is_an_unexpected_answer(
    name: str, body: bytes
) -> None:
    connector, _, _ = a_connector_told(name, Reply(body=body))
    with pytest.raises(UnexpectedAnswerError) as raised:
        connector.postings(company=a_board(name).company)
    assert raised.value.reason == "the answer is not JSON"


@pytest.mark.parametrize(
    argnames=("name", "body", "reason"),
    argvalues=[
        ("ashby", b"{}", "the answer has no `jobs`"),
        ("ashby", b"[]", "the answer has no `jobs`"),
        ("ashby", b'{"jobs": {"a": 1}}', "the postings are not a list"),
        ("ashby", b'{"jobs": null}', "the postings are not a list"),
        ("ashby", b'{"jobs": [{}, "x"]}', "posting 2 is not an object"),
        ("greenhouse", b'{"status": 200}', "the answer has no `jobs`"),
        ("greenhouse", b'"jobs"', "the answer has no `jobs`"),
        ("greenhouse", b'{"jobs": "none"}', "the postings are not a list"),
        ("greenhouse", b'{"jobs": [[1]]}', "posting 1 is not an object"),
        ("lever", b"{}", "the postings are not a list"),
        ("lever", b"null", "the postings are not a list"),
        ("lever", b"[7]", "posting 1 is not an object"),
        ("recruitee", b"{}", "the answer has no `offers`"),
        ("recruitee", b"[]", "the answer has no `offers`"),
        ("recruitee", b'{"offers": null}', "the postings are not a list"),
        ("recruitee", b'{"offers": [{}, 3]}', "posting 2 is not an object"),
        ("smartrecruiters", b"{}", "the answer has no `content`"),
        ("smartrecruiters", b"[]", "the answer has no `content`"),
        (
            "smartrecruiters",
            b'{"content": {}, "totalFound": 0}',
            "the postings are not a list",
        ),
        (
            "smartrecruiters",
            b'{"content": ["x"], "totalFound": 1}',
            "posting 1 is not an object",
        ),
        ("smartrecruiters", b'{"content": []}', "the answer has no `totalFound`"),
        (
            "smartrecruiters",
            b'{"content": [], "totalFound": "0"}',
            "the answer has no `totalFound`",
        ),
        (
            "smartrecruiters",
            b'{"content": [], "totalFound": true}',
            "the answer has no `totalFound`",
        ),
    ],
)
def test_an_answer_in_another_shape_is_an_unexpected_answer(
    name: str, body: bytes, reason: str
) -> None:
    connector, _, _ = a_connector_told(name, Reply(body=body))
    with pytest.raises(UnexpectedAnswerError) as raised:
        connector.postings(company=a_board(name).company)
    assert raised.value.reason == reason


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
def test_one_posting_that_cannot_be_read_refuses_the_whole_answer(name: str) -> None:
    """Nothing is returned for the company: no posting is lost without a word
    (ADR-0020). The error says which posting, and which key.
    """
    board: Board = a_board(name)
    del board.postings[1][board.title]
    with pytest.raises(UnexpectedAnswerError) as raised:
        board.read()
    assert raised.value.reason == (
        f"posting 2 (id {board.postings[1][board.identifier]}): "
        f"{board.title}: this key is missing"
    )


# what a field may not hold, the connectors it is true for, and what is said
REFUSED: list[tuple[str, dict[str, Any], str, list[str]]] = [
    (
        "a title with nothing in it",
        {"TITLE": "   "},
        "title: String should have at least 1 character",
        NAMES,
    ),
    # a feed holds text and nothing else: a number there is a title
    (
        "a number for a title",
        {"TITLE": 7},
        "TITLE: Input should be a valid string",
        IN_JSON,
    ),
    (
        "an address that is not one of the web",
        {"ADDRESS": "javascript:alert(1)"},
        "url: Value error, an address starts with http:// or https:// and names a host",
        NAMES,
    ),
    ("no address", {"ADDRESS": None}, "ADDRESS: Input should be a valid string", NAMES),
]


@pytest.mark.parametrize(
    argnames=("name", "change", "said"),
    argvalues=[
        pytest.param(name, change, said, id=f"{name}: {what}")
        for what, change, said, names in REFUSED
        for name in names
    ],
)
def test_a_field_the_domain_refuses_refuses_the_answer(
    name: str, change: dict[str, Any], said: str
) -> None:
    board: Board = a_board(name)
    keys: dict[str, str] = {"TITLE": board.title, "ADDRESS": board.address}
    for key, value in change.items():
        board.postings[0][keys[key]] = value
    for key, written in keys.items():
        said = said.replace(key, written)
    with pytest.raises(UnexpectedAnswerError) as raised:
        board.read()
    assert raised.value.reason == (
        f"posting 1 (id {board.postings[0][board.identifier]}): {said}"
    )


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
def test_an_answer_that_gives_one_identifier_to_two_postings_is_refused_whole(
    name: str,
) -> None:
    """A posting is known from one run to the next by its identifier: nobody can
    say which of the two is that posting (ADR-0020).
    """
    board: Board = a_board(name)
    board.postings.append(
        board.postings[0] | {board.title: "The Same Identifier, Another Posting"}
    )
    with pytest.raises(UnexpectedAnswerError) as raised:
        board.read()
    assert raised.value.reason == (
        f"postings 1 and {len(board.postings)} have the same identifier "
        f"({board.postings[0][board.identifier]})"
    )


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
def test_every_refusal_of_a_posting_is_counted_in_the_reason(name: str) -> None:
    board: Board = a_board(name)
    del board.postings[0][board.title]
    del board.postings[0][board.address]
    with pytest.raises(UnexpectedAnswerError) as raised:
        board.read()
    assert raised.value.reason.endswith("this key is missing (and 1 more)")


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
@pytest.mark.parametrize(
    argnames="reply",
    argvalues=[
        Reply(status=500),
        Reply(status=429, headers={"Retry-After": "3600"}),
        Reply(status=403),
        Reply(status=404),
        Reply(status=302, headers={"Location": "https://elsewhere.example/"}),
        Reply(body=b"not json"),
        Reply(body=b'{"jobs": [{"id": 1}]}'),
        Reply(body=b'[{"id": "1"}]'),
        Reply(body=b"<rss><channel><item><guid>1</guid></item></channel></rss>"),
        httpx2.RemoteProtocolError("the line went dead"),
    ],
)
def test_nothing_but_an_error_of_the_domain_leaves_a_connector(
    name: str, reply: Reply | Exception
) -> None:
    connector, _, _ = a_connector_told(name, reply)
    company: Company = a_board(name).company
    with pytest.raises(SourceError) as raised:
        connector.postings(company=company)
    assert type(raised.value) is not SourceError
    assert str(raised.value).startswith(f"{name}, {company.name}: ")
