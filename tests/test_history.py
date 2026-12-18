"""What is kept of a posting: the figures of an answer, a version, a kept posting, and
the answers no store keeps.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from typing import Any

from pydantic import ValidationError
import pytest

from hustleops.domain.history import (
    Figures,
    Kept,
    Streak,
    Version,
    aware,
    refuse_what_cannot_be_kept,
)
from tests.fakes import ACME, a_posting

SEEN: datetime = datetime(2026, 12, 18, 8, 0, tzinfo=UTC)


def a_version(**changes: Any) -> Version:
    fields: dict[str, Any] = {
        "number": 1,
        "posting": a_posting(),
        "first_seen_at": SEEN,
        "last_seen_at": SEEN,
    }
    return Version.model_validate(obj=fields | changes)


def test_the_figures_of_an_answer_are_five_counts() -> None:
    figures: Figures = Figures(read=7, new=2, changed=1, gone=3, back=1)
    assert figures.model_dump() == {
        "read": 7,
        "new": 2,
        "changed": 1,
        "gone": 3,
        "back": 1,
    }


@pytest.mark.parametrize(
    argnames="name", argvalues=["read", "new", "changed", "gone", "back"]
)
def test_a_figure_is_never_below_zero_and_never_left_out(name: str) -> None:
    counts: dict[str, int] = {"read": 1, "new": 1, "changed": 0, "gone": 0, "back": 0}
    with pytest.raises(expected_exception=ValidationError):
        Figures.model_validate(obj=counts | {name: -1})
    del counts[name]
    with pytest.raises(expected_exception=ValidationError):
        Figures.model_validate(obj=counts)


@pytest.mark.parametrize(
    argnames=("figures", "shown_before"),
    argvalues=[
        (Figures(read=7, new=2, changed=1, gone=3, back=1), 7),
        (Figures(read=4, new=4, changed=0, gone=0, back=0), 0),
        (Figures(read=0, new=0, changed=0, gone=6, back=0), 6),
        (Figures(read=5, new=0, changed=5, gone=0, back=0), 5),
        (Figures(read=3, new=0, changed=0, gone=0, back=3), 0),
    ],
    ids=[
        "a usual answer",
        "a first answer",
        "a board that closed",
        "all changed",
        "all back",
    ],
)
def test_the_figures_say_how_many_postings_the_source_showed_before(
    figures: Figures, shown_before: int
) -> None:
    """Those of the answer that were already shown, and those it no longer has."""
    assert figures.shown_before == shown_before


def test_a_streak_counts_at_least_one_run_and_may_have_no_last_answer() -> None:
    assert Streak(runs=3, last_read_at=SEEN).last_read_at == SEEN
    assert Streak(runs=1).last_read_at is None
    with pytest.raises(expected_exception=ValidationError):
        Streak(runs=0)
    with pytest.raises(expected_exception=ValidationError):
        Streak(runs=2, last_read_at=SEEN.replace(tzinfo=None))


def test_a_kept_posting_is_read_as_its_last_version() -> None:
    later: datetime = SEEN + timedelta(days=2)
    kept: Kept = Kept(
        source_id="4012",
        first_seen_at=SEEN,
        last_seen_at=later,
        versions=(
            a_version(last_seen_at=SEEN + timedelta(days=1)),
            a_version(
                number=2,
                posting=a_posting(title="Senior Backend Engineer"),
                first_seen_at=later,
                last_seen_at=later,
            ),
        ),
    )
    assert kept.current.title == "Senior Backend Engineer"
    assert kept.versions[0].posting.title == "Backend Engineer, Fleet Telemetry"
    assert kept.gone_at is None


@pytest.mark.parametrize(
    argnames="changes",
    argvalues=[
        {"number": 0},
        {"first_seen_at": SEEN.replace(tzinfo=None)},
        {"last_seen_at": "yesterday"},
        {"posting": None},
    ],
    ids=["a version 0", "a moment without a time zone", "no moment", "no posting"],
)
def test_a_version_that_says_nothing_is_refused(changes: dict[str, Any]) -> None:
    with pytest.raises(expected_exception=ValidationError):
        a_version(**changes)


def test_a_moment_given_to_a_store_says_its_time_zone() -> None:
    aware(at=SEEN)
    aware(at=datetime(2026, 12, 18, 9, 0, tzinfo=timezone(offset=timedelta(hours=1))))
    with pytest.raises(expected_exception=ValueError, match="says its time zone"):
        aware(at=SEEN.replace(tzinfo=None))


def test_an_answer_that_names_an_identifier_twice_is_not_kept() -> None:
    """Which of the two would be the posting? Nobody can say."""
    with pytest.raises(
        expected_exception=ValueError, match="names the identifier 4012 twice"
    ):
        refuse_what_cannot_be_kept(
            company=ACME,
            postings=[a_posting(), a_posting(source_id="4013"), a_posting()],
            at=SEEN,
        )


@pytest.mark.parametrize(
    argnames="changes",
    argvalues=[{"company": "Globex Analytics"}, {"source": "lever"}],
    ids=["the posting of another company", "the posting of another source"],
)
def test_an_answer_with_the_posting_of_somebody_else_is_not_kept(
    changes: dict[str, str],
) -> None:
    with pytest.raises(
        expected_exception=ValueError, match="not of Acme Robotics at fake"
    ):
        refuse_what_cannot_be_kept(
            company=ACME, postings=[a_posting(), a_posting(**changes)], at=SEEN
        )


def test_an_answer_read_at_a_moment_without_a_time_zone_is_not_kept() -> None:
    with pytest.raises(expected_exception=ValueError, match="says its time zone"):
        refuse_what_cannot_be_kept(
            company=ACME, postings=[a_posting()], at=SEEN.replace(tzinfo=None)
        )


def test_an_answer_with_nothing_in_it_can_be_kept() -> None:
    refuse_what_cannot_be_kept(company=ACME, postings=[], at=SEEN)
