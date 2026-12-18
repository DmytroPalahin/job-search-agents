"""What every connector owes the port, checked once for each of them.

A connector reads one source, and all of them keep the same promise: the address its
source documents, postings in the shape of the port, and an error of the domain for
everything that goes wrong. The four cases every source has are here: a usual answer,
an empty one, a company the source does not know, a posting without a place. What is
particular to a source, the key that becomes a field, is in the tests of its connector.

The answers are invented (`tests/answers/`, ADR-0018) and the network is a script.
"""

from __future__ import annotations

from collections.abc import MutableMapping
import json
import re
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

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
from tests.fakes import ANSWERS, Reply, a_connector, example_company, recorded

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

NAMES: list[str] = sorted(CONNECTORS)
CASES: set[str] = {"usual", "empty", "unknown-company", "no-place"}
# for each connector, the address it asks for the company of the example watchlist
ADDRESSES: dict[str, str] = {
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/initech-cloud-example",
    "greenhouse": (
        "https://boards-api.greenhouse.io/v1/boards/acme-robotics-example/jobs"
        "?content=true"
    ),
    "lever": "https://api.lever.co/v0/postings/globex-analytics-example?mode=json",
}
# the hosts a source writes in the addresses of its postings, and the hosts of what
# the invented texts link to
HOSTS_OF_POSTINGS: dict[str, str] = {
    "ashby": "jobs.ashbyhq.com",
    "greenhouse": "job-boards.greenhouse.io",
    "lever": "jobs.lever.co",
}
# where the postings are in the answer of each source, and the keys a test changes
LISTED_UNDER: dict[str, str | None] = {
    "ashby": "jobs",
    "greenhouse": "jobs",
    "lever": None,
}
TITLE: dict[str, str] = {"ashby": "title", "greenhouse": "title", "lever": "text"}
ADDRESS: dict[str, str] = {
    "ashby": "jobUrl",
    "greenhouse": "absolute_url",
    "lever": "hostedUrl",
}


def usual(*, name: str) -> tuple[Any, list[dict[str, Any]]]:
    """The usual answer of a source, read as JSON, and its postings: a test changes
    one of them and gives the answer back with `body_of`.
    """
    answer: Any = json.loads(recorded(connector=name, case="usual"))
    key: str | None = LISTED_UNDER[name]
    return answer, answer if key is None else answer[key]


def body_of(*, answer: Any) -> bytes:
    return json.dumps(obj=answer).encode()


def read(*, name: str, reply: Reply) -> Sequence[Posting]:
    """What a connector returns for the company of the example, on one reply."""
    connector, _, _ = a_connector(name, reply)
    return connector.postings(company=example_company(connector=name))


# the registry


def test_the_registry_names_the_three_connectors() -> None:
    assert NAMES == ["ashby", "greenhouse", "lever"]
    for name, connector in CONNECTORS.items():
        assert issubclass(connector, Connector)
        assert connector.name == name


def test_the_registry_cannot_be_written_to() -> None:
    assert isinstance(CONNECTORS, MappingProxyType)
    assert not isinstance(CONNECTORS, MutableMapping)


def test_the_example_watchlist_names_connectors_the_package_has() -> None:
    """Each of them once: the example shows the settings of every connector."""
    for name in NAMES:
        company: Company = example_company(connector=name)
        assert CONNECTORS[name].settings.model_validate(obj=company.settings)


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
def test_a_connector_keeps_the_port_of_a_source(name: str) -> None:
    connector, _, _ = a_connector(name, Reply())
    source: Source = connector
    assert isinstance(source, Source)
    assert source.name == name


# the answers the tests read


def test_every_connector_has_its_four_answers_and_no_other_folder_has_one() -> None:
    folders: list[Path] = sorted(path for path in ANSWERS.iterdir() if path.is_dir())
    assert [folder.name for folder in folders] == NAMES
    for folder in folders:
        assert {file.stem for file in folder.iterdir()} == CASES, folder.name
        for file in folder.glob(pattern="*.json"):
            json.loads(file.read_bytes())


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
def test_the_addresses_of_a_recorded_answer_name_an_invented_company(
    name: str,
) -> None:
    """What a recorded answer links to is the board of the example, or a site that
    cannot exist: no real company, and no mail address.
    """
    token: str = next(iter(example_company(connector=name).settings.values()))
    assert token.endswith("-example")
    for file in sorted((ANSWERS / name).iterdir()):
        text: str = file.read_text(encoding="utf-8")
        assert "@" not in text, file.name
        for host, path in re.findall(
            pattern=r"https?://([^/\"\s]+)(/[^\"\s<&]*)?", string=text
        ):
            if host == HOSTS_OF_POSTINGS[name]:
                assert path.startswith(f"/{token}/"), f"{file.name}: {host}{path}"
            else:
                assert host == "app.greenhouse.io" or host.endswith(".example"), (
                    f"{file.name}: {host}"
                )


# a usual answer


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
def test_a_connector_asks_the_address_its_source_documents_once(name: str) -> None:
    connector, script, clock = a_connector(
        name, Reply(body=recorded(connector=name, case="usual"))
    )
    connector.postings(company=example_company(connector=name))
    assert [str(request.url) for request in script.requests] == [ADDRESSES[name]]
    assert script.requests[0].method == "GET"
    assert clock.waits == []


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
def test_the_postings_of_a_usual_answer_have_the_shape_of_the_port(name: str) -> None:
    company: Company = example_company(connector=name)
    postings: Sequence[Posting] = read(
        name=name, reply=Reply(body=recorded(connector=name, case="usual"))
    )
    _, shown = usual(name=name)
    assert len(postings) == len(shown) == 2
    for posting, raw in zip(postings, shown, strict=True):
        assert isinstance(posting, Posting)
        assert posting.source == name
        assert posting.company == company.name
        assert posting.source_id == str(raw["id"])
        assert posting.title == raw[TITLE[name]]
        assert posting.url == raw[ADDRESS[name]]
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
    answer, shown = usual(name=name)
    before: Sequence[Posting] = read(
        name=name, reply=Reply(body=body_of(answer=answer))
    )
    for raw in shown:
        raw["a_key_of_next_year"] = {"anything": [1, None, "at all"]}
    after: Sequence[Posting] = read(name=name, reply=Reply(body=body_of(answer=answer)))
    assert [posting.content_hash for posting in after] == [
        posting.content_hash for posting in before
    ]
    assert after[0].raw["a_key_of_next_year"] == {"anything": [1, None, "at all"]}


# an empty answer


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
def test_an_empty_answer_is_no_posting_and_no_error(name: str) -> None:
    postings: Sequence[Posting] = read(
        name=name, reply=Reply(body=recorded(connector=name, case="empty"))
    )
    assert list(postings) == []


# a company the source does not know


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
def test_a_company_the_source_does_not_know_is_an_unknown_company(name: str) -> None:
    company: Company = example_company(connector=name)
    connector, script, clock = a_connector(
        name, Reply(status=404, body=recorded(connector=name, case="unknown-company"))
    )
    with pytest.raises(UnknownCompanyError) as raised:
        connector.postings(company=company)
    assert raised.value.source == name
    assert raised.value.company == company.name
    assert raised.value.reason == "the source has no company under these settings (404)"
    # the source said no: it is not asked again
    assert len(script.requests) == 1
    assert clock.waits == []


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


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
def test_the_identifier_of_a_company_cannot_lead_to_another_address(name: str) -> None:
    """It is written into the address as one piece of its path, whatever it holds."""
    company: Company = example_company(connector=name)
    key: str = next(iter(company.settings))
    odd: Company = Company(
        name=company.name,
        connector=name,
        settings={**company.settings, key: "../other board?x=1#y"},
    )
    connector, script, _ = a_connector(name, Reply(status=404))
    with pytest.raises(UnknownCompanyError):
        connector.postings(company=odd)
    usual_path: str = httpx2.URL(url=ADDRESSES[name]).raw_path.decode()
    asked: httpx2.URL = script.requests[0].url
    assert asked.host == httpx2.URL(url=ADDRESSES[name]).host
    assert asked.raw_path.decode() == usual_path.replace(
        company.settings[key], "..%2Fother%20board%3Fx%3D1%23y"
    )


# a posting without a place


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
def test_a_posting_without_a_place_has_none_and_everything_else(name: str) -> None:
    postings: Sequence[Posting] = read(
        name=name, reply=Reply(body=recorded(connector=name, case="no-place"))
    )
    assert len(postings) == 1
    assert postings[0].place is None
    assert postings[0].title
    assert postings[0].text
    assert postings[0].url.startswith("https://")


# what goes wrong ends as an error of the domain


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
@pytest.mark.parametrize(argnames="status", argvalues=[401, 403])
def test_a_source_that_asks_for_a_login_or_forbids_is_a_refusal(
    name: str, status: int
) -> None:
    connector, script, _ = a_connector(name, Reply(status=status, body=b"Forbidden"))
    with pytest.raises(SourceRefusedError) as raised:
        connector.postings(company=example_company(connector=name))
    assert raised.value.reason == f"the source asks for a login or forbids ({status})"
    assert len(script.requests) == 1


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
def test_a_source_that_keeps_saying_too_often_is_a_refusal(name: str) -> None:
    connector, script, clock = a_connector(name, Reply(status=429))
    with pytest.raises(SourceRefusedError) as raised:
        connector.postings(company=example_company(connector=name))
    assert raised.value.reason == "the source answered 429, asked 4 times"
    assert len(script.requests) == 4
    assert clock.waits == [1.0, 2.0, 4.0]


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
    connector, script, _ = a_connector(name, reply)
    with pytest.raises(SourceUnavailableError) as raised:
        connector.postings(company=example_company(connector=name))
    assert raised.value.reason == reason
    assert raised.value.source == name
    assert len(script.requests) == 4


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
@pytest.mark.parametrize(argnames="status", argvalues=[204, 301, 400, 410])
def test_a_status_no_connector_expects_is_an_unexpected_answer(
    name: str, status: int
) -> None:
    connector, _, _ = a_connector(name, Reply(status=status, body=b""))
    with pytest.raises(UnexpectedAnswerError) as raised:
        connector.postings(company=example_company(connector=name))
    assert raised.value.reason == f"the source answered {status}"


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
@pytest.mark.parametrize(
    argnames="body", argvalues=[b"", b"<html>Maintenance</html>", b"\xff\xfe"]
)
def test_an_answer_that_is_not_json_is_an_unexpected_answer(
    name: str, body: bytes
) -> None:
    connector, _, _ = a_connector(name, Reply(body=body))
    with pytest.raises(UnexpectedAnswerError) as raised:
        connector.postings(company=example_company(connector=name))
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
    ],
)
def test_an_answer_in_another_shape_is_an_unexpected_answer(
    name: str, body: bytes, reason: str
) -> None:
    connector, _, _ = a_connector(name, Reply(body=body))
    with pytest.raises(UnexpectedAnswerError) as raised:
        connector.postings(company=example_company(connector=name))
    assert raised.value.reason == reason


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
def test_one_posting_that_cannot_be_read_refuses_the_whole_answer(name: str) -> None:
    """Nothing is returned for the company: no posting is lost without a word
    (ADR-0020). The error says which posting, and which key.
    """
    answer, shown = usual(name=name)
    del shown[1][TITLE[name]]
    connector, _, _ = a_connector(name, Reply(body=body_of(answer=answer)))
    with pytest.raises(UnexpectedAnswerError) as raised:
        connector.postings(company=example_company(connector=name))
    assert raised.value.reason == (
        f"posting 2 (id {shown[1]['id']}): {TITLE[name]}: this key is missing"
    )


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
@pytest.mark.parametrize(
    argnames=("change", "said"),
    argvalues=[
        ({"TITLE": "   "}, "title: String should have at least 1 character"),
        ({"TITLE": 7}, "TITLE: Input should be a valid string"),
        (
            {"ADDRESS": "javascript:alert(1)"},
            "url: Value error, an address starts with http:// or https:// and names a host",
        ),
        ({"ADDRESS": None}, "ADDRESS: Input should be a valid string"),
    ],
    ids=[
        "a title with nothing in it",
        "a number for a title",
        "an address that is not one of the web",
        "no address",
    ],
)
def test_a_field_the_domain_refuses_refuses_the_answer(
    name: str, change: dict[str, Any], said: str
) -> None:
    keys: dict[str, str] = {"TITLE": TITLE[name], "ADDRESS": ADDRESS[name]}
    answer, shown = usual(name=name)
    for key, value in change.items():
        shown[0][keys[key]] = value
    for key, written in keys.items():
        said = said.replace(key, written)
    connector, _, _ = a_connector(name, Reply(body=body_of(answer=answer)))
    with pytest.raises(UnexpectedAnswerError) as raised:
        connector.postings(company=example_company(connector=name))
    assert raised.value.reason == f"posting 1 (id {shown[0]['id']}): {said}"


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
def test_an_answer_that_gives_one_identifier_to_two_postings_is_refused_whole(
    name: str,
) -> None:
    """A posting is known from one run to the next by its identifier: nobody can
    say which of the two is that posting (ADR-0020).
    """
    answer, shown = usual(name=name)
    shown.append(shown[0] | {TITLE[name]: "The Same Identifier, Another Posting"})
    connector, _, _ = a_connector(name, Reply(body=body_of(answer=answer)))
    with pytest.raises(UnexpectedAnswerError) as raised:
        connector.postings(company=example_company(connector=name))
    assert raised.value.reason == (
        f"postings 1 and {len(shown)} have the same identifier ({shown[0]['id']})"
    )


@pytest.mark.parametrize(argnames="name", argvalues=NAMES)
def test_every_refusal_of_a_posting_is_counted_in_the_reason(name: str) -> None:
    answer, shown = usual(name=name)
    del shown[0][TITLE[name]]
    del shown[0][ADDRESS[name]]
    connector, _, _ = a_connector(name, Reply(body=body_of(answer=answer)))
    with pytest.raises(UnexpectedAnswerError) as raised:
        connector.postings(company=example_company(connector=name))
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
        httpx2.RemoteProtocolError("the line went dead"),
    ],
)
def test_nothing_but_an_error_of_the_domain_leaves_a_connector(
    name: str, reply: Reply | Exception
) -> None:
    connector, _, _ = a_connector(name, reply)
    with pytest.raises(SourceError) as raised:
        connector.postings(company=example_company(connector=name))
    assert type(raised.value) is not SourceError
    assert str(raised.value).startswith(
        f"{name}, {example_company(connector=name).name}: "
    )
