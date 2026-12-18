"""The errors of the domain, each with a name.

Collection fails loudly (ADR-0002), and what is done next depends on why: a source that
refuses is left alone, one that does not answer is asked again at the next run, an
answer in another shape means a connector to repair, a company that is unknown means a
watchlist to correct. A connector raises one of these and nothing else, so that the
code that calls it never reads the error of an HTTP library.
"""


class SourceError(Exception):
    """A source did not give the postings of a company.

    It is never raised as such: each reason is a class below. It says which source,
    for which company, and why, in words a person can act on.
    """

    def __init__(self, *, source: str, company: str, reason: str) -> None:
        super().__init__(f"{source}, {company}: {reason}")
        self.source: str = source
        self.company: str = company
        self.reason: str = reason


class SourceRefusedError(SourceError):
    """The source will not serve the request: it asks for a login, forbids, or says
    that it was asked too often.

    A connector stops there and does not insist (ADR-0007).
    """


class SourceUnavailableError(SourceError):
    """The source did not answer: no answer in time, a connection that fails, or a
    server that keeps failing.

    Nothing is wrong with the watchlist or with the connector: the next run asks
    again, and a source that stays silent run after run is one to look at.
    """


class UnexpectedAnswerError(SourceError):
    """The source answered in a shape the connector does not read.

    The interface of the source changed, or the settings of the company point at
    something else than its postings: nothing is guessed from such an answer.
    """


class UnknownCompanyError(SourceError):
    """The source has no company under these settings.

    The watchlist names it wrong, or the company left the source.
    """
