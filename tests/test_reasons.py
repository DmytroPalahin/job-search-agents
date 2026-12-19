"""Why a posting cannot be read, in the words of the project.

A connector reads a posting into a model, and pydantic refuses what does not fit. What
it says is written for whoever wrote the model: `String should match pattern '\\S'`.
The summary of a run is read by whoever watches the companies, so the mistakes an
answer can make each have a sentence of the project
(`hustleops.adapters.sources.reading.REASONS`), and any other keeps the words of
pydantic. The shared tests of `tests/test_connectors.py` read the same sentences in the
reason of a company that was not read.
"""

from typing import Any, Literal

from pydantic import AwareDatetime, ValidationError
import pytest

from hustleops.adapters.sources.reading import REASONS, Shown, said
from hustleops.domain.value import Address, Name, Text


class Place(Shown):
    """Where a posting is, as a source of the tests writes it."""

    city: str | None = None


class Read(Shown):
    """A posting of the tests: one key of each kind a connector reads."""

    name: Name = "Data Engineer"
    text: Text = "<p>What the work is.</p>"
    count: int = 1
    listed: bool = True
    place: Place | None = None
    figures: dict[str, int] | None = None
    places: tuple[str, ...] = ()
    lists: list[str] | None = None
    at: AwareDatetime | None = None
    kind: Literal["office", "remote"] = "office"
    url: Address = "https://jobs.acme-robotics.example/1"


class Needed(Shown):
    """A posting of the tests that must say what it is."""

    id: str


# a key, what the answer holds under it, the name pydantic gives the mistake, and the
# sentence of the project
MISTAKES: list[tuple[str, Any, str, str]] = [
    ("name", 7, "string_type", "this is not a text"),
    ("name", None, "string_type", "this is not a text"),
    ("text", "  \n", "string_pattern_mismatch", "this text is empty"),
    ("name", "  ", "string_too_short", "this text is empty"),
    ("count", [1], "int_type", "this is not a whole number"),
    ("count", "seven", "int_parsing", "this is not a whole number"),
    ("count", 1.5, "int_from_float", "this is not a whole number"),
    ("listed", [1], "bool_type", "this is neither true nor false"),
    ("listed", "perhaps", "bool_parsing", "this is neither true nor false"),
    ("figures", "Lyon", "dict_type", "this is not an object"),
    ("place", "Lyon", "model_type", "this is not an object"),
    ("lists", "Lyon", "list_type", "this is not a list"),
    ("places", "Lyon", "tuple_type", "this is not a list"),
    ("at", [1], "datetime_type", "this is not a date with its time"),
    ("at", 1e30, "datetime_parsing", "this is not a date with its time"),
    (
        "at",
        "yesterday",
        "datetime_from_date_parsing",
        "this is not a date with its time",
    ),
    (
        "at",
        "2026-12-01T09:30:00",
        "timezone_aware",
        "this date does not say its time zone",
    ),
]


def refusal(*, shape: type[Shown], answer: dict[str, Any]) -> ValidationError:
    """What pydantic raises when this answer is read into this model."""
    with pytest.raises(expected_exception=ValidationError) as refused:
        shape.model_validate(obj=answer)
    return refused.value


@pytest.mark.parametrize(
    argnames=("key", "value", "kind", "sentence"),
    argvalues=MISTAKES,
    ids=[f"{kind}: {key} = {value!r}" for key, value, kind, _ in MISTAKES],
)
def test_a_mistake_of_an_answer_is_said_in_the_words_of_the_project(
    key: str, value: object, kind: str, sentence: str
) -> None:
    error: ValidationError = refusal(shape=Read, answer={key: value})
    assert error.errors()[0]["type"] == kind
    assert said(error=error) == f"{key}: {sentence}"


def test_a_key_that_is_missing_is_said_to_be() -> None:
    error: ValidationError = refusal(shape=Needed, answer={})
    assert error.errors()[0]["type"] == "missing"
    assert said(error=error) == "id: this key is missing"


def test_every_sentence_of_the_project_is_read_by_a_test() -> None:
    """A sentence nobody reads would be a promise nobody checks: each mistake that
    has one is made above.
    """
    made: set[str] = {kind for _, _, kind, _ in MISTAKES} | {"missing"}
    assert made == set(REASONS)


def test_no_sentence_of_the_project_speaks_as_pydantic_does() -> None:
    for sentence in REASONS.values():
        assert sentence.startswith("this ")
        assert "should" not in sentence
        assert "Input" not in sentence


def test_a_rule_of_the_project_is_said_as_the_project_wrote_it() -> None:
    """pydantic starts the sentence of a rule of the domain with `Value error, `:
    the rule says it all alone.
    """
    error: ValidationError = refusal(shape=Read, answer={"url": "javascript:alert(1)"})
    assert said(error=error) == (
        "url: an address starts with http:// or https:// and names a host"
    )


def test_a_mistake_the_project_has_no_sentence_for_keeps_the_words_of_pydantic() -> (
    None
):
    """What it says names the values that are accepted: nothing is lost by keeping
    it.
    """
    error: ValidationError = refusal(shape=Read, answer={"kind": "hybrid"})
    assert error.errors()[0]["type"] not in REASONS
    assert said(error=error) == "kind: Input should be 'office' or 'remote'"


def test_the_first_mistake_is_said_and_the_others_are_counted() -> None:
    error: ValidationError = refusal(
        shape=Read, answer={"name": 7, "text": " ", "count": "seven"}
    )
    assert said(error=error) == "name: this is not a text (and 2 more)"
