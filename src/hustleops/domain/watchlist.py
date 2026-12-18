"""The watchlist: the companies to watch, and how each one is read.

A company is watched through one kind of source, read by its connector. What the
connector needs to find the company there (the name of a board, of a site) is the
settings of the company: the connector knows what they mean, the watchlist only carries
them.
"""

from collections.abc import Mapping

from pydantic import Field

from hustleops.domain.value import Name, Value


class Company(Value):
    """A company of the watchlist: who is watched, through what, with which settings."""

    # the company, as the owner of the watchlist names it: its postings carry this name
    name: Name
    # the kind of source that publishes its postings, by the name of the connector
    # that reads it: `greenhouse`
    connector: Name
    # what the connector needs to find the company at the source: `{"board": "acme"}`
    settings: Mapping[str, Name] = Field(default_factory=dict)
