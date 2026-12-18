"""A connector: the class that reads one kind of source for every company that
publishes there.

It keeps the port of a source (`hustleops.ports.source.Source`) and adds what the
registry needs to know of it: its name, and the settings a company of the watchlist
must give to be found at that source.
"""

from abc import ABC, abstractmethod
from collections.abc import Sequence
from typing import ClassVar

from hustleops.adapters.http_client import HttpClient
from hustleops.adapters.sources.reading import Reading
from hustleops.domain.posting import Posting
from hustleops.domain.value import Value
from hustleops.domain.watchlist import Company


class Connector(ABC):
    """One kind of source, read through the client the connectors share."""

    # the kind of source: what a company of the watchlist writes as its `connector`,
    # and what each posting carries as its `source`
    name: ClassVar[str]
    # what a company of the watchlist gives to be found at this source
    settings: ClassVar[type[Value]]

    def __init__(self, *, client: HttpClient) -> None:
        self.client: HttpClient = client

    @abstractmethod
    def postings(self, *, company: Company) -> Sequence[Posting]:
        """Return every posting the source shows for this company, at this moment."""

    def reading(self, *, company: Company) -> Reading:
        """One question to this source, for this company."""
        return Reading(source=self.name, company=company, client=self.client)
