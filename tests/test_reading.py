"""A connector that reads the site of a company: the rules of the site come first.

A source that is read on the career site of each company is read under the
`robots.txt` of that site (ADR-0027): the connector says so, the client reads the
file, and what the file forbids ends as a refusal of the domain. The connector here
is one the tests wrote, on an invented site; the network is a script.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

import httpx2
import pytest

from hustleops.adapters.sources import CONNECTORS
from hustleops.adapters.sources.connector import Connector
from hustleops.domain.errors import (
    SourceError,
    SourceRefusedError,
    SourceUnavailableError,
)
from hustleops.domain.value import Name, Value
from hustleops.domain.watchlist import Company
from tests.fakes import Reply, Routes, a_client_on, example_company

if TYPE_CHECKING:
    from collections.abc import Sequence

    from hustleops.domain.posting import Posting

SITE = "https://careers.acme-robotics.example"
RULES = f"{SITE}/robots.txt"
JOBS = f"{SITE}/jobs.json"
ACME: Company = Company(
    name="Acme Robotics",
    connector="career-site",
    settings={"site": "careers.acme-robotics.example"},
)


class SiteSettings(Value):
    """What a company gives to be found on its own site: the host of the site."""

    site: Name


class CareerSite(Connector):
    """A connector of the tests: it asks one address on the site of the company."""

    name: ClassVar[str] = "career-site"
    settings: ClassVar[type[Value]] = SiteSettings
    on_a_site: ClassVar[bool] = True

    def postings(self, *, company: Company) -> Sequence[Posting]:
        wanted: SiteSettings = self.reading(company=company).settings(
            shape=SiteSettings
        )
        self.reading(company=company).answer(url=f"https://{wanted.site}/jobs.json")
        return []


def read(routes: Routes) -> Sequence[Posting]:
    """What the connector of the tests returns for Acme, on these addresses."""
    client, _ = a_client_on(routes)
    return CareerSite(client=client).postings(company=ACME)


def rules(text: str) -> Reply:
    """The `robots.txt` a site answers with."""
    return Reply(body=text.encode())


def test_a_connector_reads_a_documented_host_unless_it_says_otherwise() -> None:
    assert Connector.on_a_site is False


# the connectors of the package that read a host their source documents
ON_A_HOST: list[str] = sorted(
    name for name, connector in CONNECTORS.items() if not connector.on_a_site
)


def test_two_connectors_of_the_package_read_the_site_of_a_company() -> None:
    """Recruitee and Teamtailor are read on the career site of each company; the
    others on a host of their source, SmartRecruiters among them (ADR-0027).
    """
    assert ON_A_HOST == ["ashby", "greenhouse", "lever", "smartrecruiters"]
    assert sorted(set(CONNECTORS) - set(ON_A_HOST)) == ["recruitee", "teamtailor"]


@pytest.mark.parametrize(argnames="name", argvalues=ON_A_HOST)
def test_a_connector_of_a_documented_host_does_not_ask_for_the_rules(name: str) -> None:
    routes: Routes = Routes({}, otherwise=Reply(status=404))
    client, _ = a_client_on(routes)
    with pytest.raises(SourceError):
        CONNECTORS[name](client=client).postings(
            company=example_company(connector=name)
        )
    assert len(routes.asked) == 1
    assert not routes.asked[0].endswith("/robots.txt")


def test_a_connector_that_reads_a_site_has_its_rules_read_first() -> None:
    routes: Routes = Routes(
        {RULES: rules("User-agent: *\nDisallow: /app/\n"), JOBS: Reply()}
    )
    assert read(routes) == []
    assert routes.asked == [RULES, JOBS]


def test_a_site_without_rules_is_read() -> None:
    routes: Routes = Routes({RULES: Reply(status=404), JOBS: Reply()})
    assert read(routes) == []
    assert routes.asked == [RULES, JOBS]


def test_an_address_the_rules_of_the_site_forbid_is_a_refusal() -> None:
    routes: Routes = Routes({RULES: rules("User-agent: *\nDisallow: /\n")})
    with pytest.raises(SourceRefusedError) as raised:
        read(routes)
    assert raised.value.source == "career-site"
    assert raised.value.company == "Acme Robotics"
    assert raised.value.reason == "the robots.txt of the host forbids this address"
    # the site said no before the question: its address was not asked
    assert routes.asked == [RULES]


def test_a_site_that_asks_for_too_long_a_pause_is_a_refusal() -> None:
    routes: Routes = Routes({RULES: rules("User-agent: *\nCrawl-delay: 600\n")})
    with pytest.raises(SourceRefusedError) as raised:
        read(routes)
    assert raised.value.reason == (
        "the robots.txt of the host asks for 600 seconds between two requests: "
        "more than the 60 the client waits"
    )
    assert routes.asked == [RULES]


@pytest.mark.parametrize(
    argnames=("reply", "reason"),
    argvalues=[
        (Reply(status=503), "the source answered 503, asked 4 times"),
        (
            httpx2.ConnectError("no route"),
            "the request failed (ConnectError: no route), asked 4 times",
        ),
    ],
    ids=["a server that fails", "no connection"],
)
def test_a_site_whose_rules_cannot_be_read_is_unavailable(
    reply: Reply | Exception, reason: str
) -> None:
    routes: Routes = Routes({RULES: reply})
    with pytest.raises(SourceUnavailableError) as raised:
        read(routes)
    assert raised.value.reason == f"the robots.txt of the host was not read: {reason}"
    assert set(routes.asked) == {RULES}


def test_a_site_that_says_too_often_for_its_rules_is_a_refusal() -> None:
    routes: Routes = Routes({RULES: Reply(status=429)})
    with pytest.raises(SourceRefusedError) as raised:
        read(routes)
    assert raised.value.reason == (
        "the robots.txt of the host was not read: the source answered 429, "
        "asked 4 times"
    )
    assert set(routes.asked) == {RULES}
