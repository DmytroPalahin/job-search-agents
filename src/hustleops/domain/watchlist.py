"""The watchlist: the companies to watch, and how each one is read.

A company is watched through one kind of source, read by its connector. What the
connector needs to find the company there (the name of a board, of a site) is the
settings of the company: the connector knows what they mean, the watchlist only carries
them.
"""

from collections.abc import Mapping
from typing import Annotated

from pydantic import AfterValidator, Field, field_validator
from pydantic_core import PydanticCustomError

from hustleops.domain.value import Name, Value, at_least_one


class Company(Value):
    """A company of the watchlist: who is watched, through what, with which settings."""

    # the company, as the owner of the watchlist names it: its postings carry this name
    name: Name
    # the kind of source that publishes its postings, by the name of the connector
    # that reads it: `greenhouse`
    connector: Name
    # what the connector needs to find the company at the source: `{"board": "acme"}`
    settings: Mapping[str, Name] = Field(default_factory=dict)


class Watchlist(Value):
    """Every company that is watched: what a run of collection goes through."""

    companies: Annotated[tuple[Company, ...], AfterValidator(at_least_one)]

    @field_validator("companies")
    @classmethod
    def no_company_twice(cls, companies: tuple[Company, ...]) -> tuple[Company, ...]:
        """Refuse a name written twice, whatever its capitals.

        A posting carries the name of its company: two companies under one name
        would share their postings. The error says which item repeats a name, so
        that whoever reads the file can point at its line.
        """
        first: dict[str, int] = {}
        for item, company in enumerate(companies):
            name: str = company.name.casefold()
            if name in first:
                raise PydanticCustomError(
                    "company_twice",
                    "{name} is already the name of company {first}",
                    {"name": company.name, "first": first[name] + 1, "item": item},
                )
            first[name] = item
        return companies
