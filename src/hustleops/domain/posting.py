"""A posting as a source gave it: the one shape every step after collection reads.

Each source writes its postings in its own way. A connector turns them into this shape
and does nothing more: what the source wrote stays as written (the title, the place,
the text with its markup), and the answer itself is kept beside it, so that a field
nobody needed today can still be read tomorrow. Turning the text into a seniority, a
contract or a salary is the work of extraction, not of collection.
"""

from collections.abc import Mapping
import hashlib
import json

from pydantic import AwareDatetime, JsonValue

from hustleops.domain.value import Address, Name, Text, Value

# what a person reads in a posting. A change of one of these fields makes the posting
# new again for the steps that call a model; the dates and the answer as it came move
# while the posting says nothing else, and are left out (ADR-0014).
CONTENT: tuple[str, ...] = ("company", "title", "place", "url", "text")


class Posting(Value):
    """One job posting, as collected."""

    # the kind of source that gave it, by the name of its connector (`greenhouse`), and
    # the identifier that source gives the posting
    source: Name
    source_id: Name
    # the company, as the watchlist names it: the same name on every posting of one
    # company, however the source spells it
    company: Name
    title: Name
    # the place as written, `Paris, France` or `Remote - EU`; None when the source
    # names none
    place: Name | None = None
    # the address of the posting: where a person reads it and applies
    url: Address
    # the description, as the source wrote it: it may be HTML
    text: Text
    # when the source says the posting was published and last changed; None when it
    # does not say
    published_at: AwareDatetime | None = None
    updated_at: AwareDatetime | None = None
    # the answer of the source for this posting, as it came
    raw: Mapping[str, JsonValue]

    @property
    def content_hash(self) -> str:
        """Say whether the posting changed since it was last seen.

        Two postings with the same content have the same hash, whatever their dates
        and whatever else the source answered. It is the SHA-256 of the fields of
        CONTENT written as JSON in one fixed way (sorted keys, no space, UTF-8): a hash
        stored by one version of the package is found again by the next.
        """
        content: dict[str, str | None] = {name: getattr(self, name) for name in CONTENT}
        canonical: str = json.dumps(
            obj=content, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        )
        return hashlib.sha256(canonical.encode(encoding="utf-8")).hexdigest()
