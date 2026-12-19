"""The connectors, and the registry that knows each of them by its name.

A connector reads one kind of source. The registry is how the rest of the package
finds one: the watchlist is checked against it when it is read, and a run makes the
connector a company names. A source is added by writing its connector and naming it
here (ADR-0019).
"""

from collections.abc import Mapping
from types import MappingProxyType

from hustleops.adapters.sources.ashby import Ashby
from hustleops.adapters.sources.connector import Connector
from hustleops.adapters.sources.greenhouse import Greenhouse
from hustleops.adapters.sources.lever import Lever
from hustleops.adapters.sources.recruitee import Recruitee
from hustleops.adapters.sources.smartrecruiters import SmartRecruiters
from hustleops.adapters.sources.teamtailor import Teamtailor

# every connector of the package, by the name a company of the watchlist writes as
# its `connector`
CONNECTORS: Mapping[str, type[Connector]] = MappingProxyType(
    {
        connector.name: connector
        for connector in (
            Ashby,
            Greenhouse,
            Lever,
            Recruitee,
            SmartRecruiters,
            Teamtailor,
        )
    }
)
