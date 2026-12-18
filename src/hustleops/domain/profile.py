"""The profile: what one person looks for, what they refuse, and what they have done.

It is written in plain words, for whoever weighs a posting against it: a line of
`wants` or of `refuses` is a sentence, and the experience is told as it would be to a
recruiter. The typed fields a rule can settle without a model (a contract, a country)
join it with the step that matches, once extraction gives a posting the same fields.
"""

from typing import Annotated

from pydantic import AfterValidator

from hustleops.domain.value import Name, Text, Value, at_least_one


class Profile(Value):
    """The profile of the person the postings are scored for."""

    # what is looked for, one wish per line: a kind of job, a place, a contract
    wants: Annotated[tuple[Name, ...], AfterValidator(at_least_one)]
    # what rules a posting out, whatever else it says; nothing, for who refuses nothing
    refuses: tuple[Name, ...] = ()
    # the experience, as it would be told: the years, the fields, the tools
    experience: Text
