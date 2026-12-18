"""The watchlist and the profile, as typed objects: what they hold and what they refuse.

How a private file becomes one of them, and how it is refused with its line, is the
matter of the settings and of their tests; the rules here hold wherever a watchlist
or a profile is built.
"""

from typing import Any

from pydantic import ValidationError
import pytest

from hustleops.domain.profile import Profile
from hustleops.domain.watchlist import Company, Watchlist
from tests.fakes import ACME

GLOBEX: dict[str, str] = {"name": "Globex Analytics", "connector": "fake"}
PROFILE: dict[str, Any] = {
    "wants": ["a data engineering job", "Lyon, or remote from France"],
    "refuses": ["an internship"],
    "experience": "Seven years of data engineering.\nSpeaks French and English.\n",
}


def reasons(*, refused: pytest.ExceptionInfo[ValidationError]) -> list[tuple[Any, str]]:
    """Each refusal of an object: the way to the value at fault, and the reason."""
    return [(error["loc"], error["msg"]) for error in refused.value.errors()]


def test_a_watchlist_holds_its_companies_in_the_order_they_are_written() -> None:
    watchlist: Watchlist = Watchlist.model_validate(obj={"companies": [ACME, GLOBEX]})
    assert watchlist.companies == (
        ACME,
        Company(name="Globex Analytics", connector="fake"),
    )


def test_a_watchlist_without_a_company_is_refused() -> None:
    """It would watch nothing, and say nothing about it."""
    with pytest.raises(expected_exception=ValidationError) as refused:
        Watchlist.model_validate(obj={"companies": []})
    assert reasons(refused=refused) == [(("companies",), "at least one is needed")]


@pytest.mark.parametrize(
    argnames="again", argvalues=["Acme Robotics", "ACME ROBOTICS", " acme robotics "]
)
def test_a_name_written_twice_is_refused_whatever_its_capitals(again: str) -> None:
    """A posting carries the name of its company: two companies would share theirs."""
    companies: list[Any] = [ACME, GLOBEX, {"name": again, "connector": "another"}]
    with pytest.raises(expected_exception=ValidationError) as refused:
        Watchlist.model_validate(obj={"companies": companies})
    assert reasons(refused=refused) == [
        (("companies",), f"{again.strip()} is already the name of company 1")
    ]
    # the item at fault, for whoever knows the lines of the file
    assert refused.value.errors()[0]["ctx"]["item"] == 2


def test_a_company_that_is_wrong_is_the_only_refusal_of_its_watchlist() -> None:
    """Not also "at least one is needed", for the list its refusal left empty."""
    with pytest.raises(expected_exception=ValidationError) as refused:
        Watchlist.model_validate(obj={"companies": [{"name": "Acme Robotics"}]})
    assert reasons(refused=refused) == [
        (("companies", 0, "connector"), "Field required")
    ]


def test_a_profile_holds_what_is_wanted_what_is_refused_and_the_experience() -> None:
    profile: Profile = Profile.model_validate(obj=PROFILE)
    assert profile.wants == ("a data engineering job", "Lyon, or remote from France")
    assert profile.refuses == ("an internship",)
    assert profile.experience == PROFILE["experience"]


def test_a_profile_may_refuse_nothing() -> None:
    wanted: dict[str, Any] = {
        name: value for name, value in PROFILE.items() if name != "refuses"
    }
    assert Profile.model_validate(obj=wanted).refuses == ()


@pytest.mark.parametrize(
    argnames=("changes", "refusal"),
    argvalues=[
        ({"wants": []}, (("wants",), "at least one is needed")),
        (
            {"wants": ["a job", " "]},
            (("wants", 1), "String should have at least 1 character"),
        ),
        ({"refuses": [7]}, (("refuses", 0), "Input should be a valid string")),
        (
            {"experience": " \n"},
            (("experience",), "String should match pattern '\\S'"),
        ),
        ({"salary": "60 000"}, (("salary",), "Extra inputs are not permitted")),
    ],
    ids=[
        "nothing is wanted",
        "a wish with nothing in it",
        "a refusal that is not text",
        "an experience with nothing to read",
        "a key the profile does not know",
    ],
)
def test_a_profile_written_wrong_is_refused(
    changes: dict[str, Any], refusal: tuple[Any, str]
) -> None:
    with pytest.raises(expected_exception=ValidationError) as refused:
        Profile.model_validate(obj=PROFILE | changes)
    assert reasons(refused=refused) == [refusal]
