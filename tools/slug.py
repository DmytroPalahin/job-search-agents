"""Heading anchors computed exactly like GitHub: a test follows each link to a heading of a Markdown file."""

from __future__ import annotations

import unicodedata


def slugify(text: str) -> str:
    """Return the anchor GitHub gives to a heading with this rendered text.

    GitHub lowercases the text, keeps letters, marks, numbers, connector punctuation, spaces and
    hyphens, drops everything else (emoji, punctuation) and turns each space into a hyphen.
    """
    kept: list[str] = []
    for char in text.lower():
        category: str = unicodedata.category(char)
        if char in " -" or category[0] in "LMN" or category == "Pc":
            kept.append(char)
    return "".join(kept).replace(" ", "-")


class Slugger:
    """Give unique anchors to the headings of one document, as GitHub does: name, name-1, name-2..."""

    def __init__(self) -> None:
        self._seen: dict[str, int] = {}

    def slug(self, text: str) -> str:
        base: str = slugify(text=text)
        candidate: str = base
        while candidate in self._seen:
            self._seen[base] += 1
            candidate = f"{base}-{self._seen[base]}"
        self._seen[candidate] = 0
        return candidate
