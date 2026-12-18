"""The port of the store, checked on every store there is.

The same tests run on the store in memory the other tests use (`tests/fakes.py`) and
on the adapter of PostgreSQL, against a real database (ADR-0025): what the port
promises holds for both, so that a test of the command on the first says something of
the second. What is particular to PostgreSQL is in `tests/test_postgres.py`.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from typing import TYPE_CHECKING

import pytest

from hustleops.domain.errors import (
    SourceUnavailableError,
    StoreError,
    UnexpectedAnswerError,
)
from hustleops.domain.history import Figures, Streak
from hustleops.domain.watchlist import Company
from hustleops.ports.store import Store
from tests.fakes import ACME, MemoryStore, a_posting

if TYPE_CHECKING:
    from collections.abc import Sequence

    from hustleops.domain.history import Kept
    from hustleops.domain.posting import Posting

# the moments of four runs, a day apart
FIRST: datetime = datetime(2026, 12, 18, 8, 0, tzinfo=UTC)
SECOND: datetime = FIRST + timedelta(days=1)
THIRD: datetime = FIRST + timedelta(days=2)
FOURTH: datetime = FIRST + timedelta(days=3)

GLOBEX: Company = Company(
    name="Globex Analytics", connector="fake", settings={"board": "globexanalytics"}
)


@pytest.fixture(params=["memory", "postgres"])
def store(request: pytest.FixtureRequest) -> Store:
    """Each store in turn: the one in memory, then PostgreSQL."""
    if request.param == "memory":
        return MemoryStore()
    return request.getfixturevalue("postgres_store")


def keep(
    store: Store, *postings: Posting, at: datetime, company: Company = ACME
) -> Figures:
    """One run that reads one company: what `collect` does for each of them."""
    run: int = store.start_run(at=at)
    figures: Figures = store.keep(run=run, company=company, postings=postings, at=at)
    store.finish_run(run=run, at=at + timedelta(seconds=5))
    return figures


def only(store: Store, *, company: Company = ACME) -> Kept:
    """The one posting a store keeps for a company."""
    kept: Sequence[Kept] = store.kept(company=company)
    assert len(kept) == 1
    return kept[0]


def test_both_stores_keep_the_port(store: Store) -> None:
    assert isinstance(store, Store)


def test_a_store_with_nothing_in_it_has_nothing_for_a_company(store: Store) -> None:
    assert list(store.kept(company=ACME)) == []


# a new posting


def test_a_posting_never_seen_is_kept_with_its_content_as_version_1(
    store: Store,
) -> None:
    posting: Posting = a_posting()
    assert keep(store, posting, at=FIRST) == Figures(
        read=1, new=1, changed=0, gone=0, back=0
    )
    kept: Kept = only(store)
    assert kept.source_id == "4012"
    assert kept.first_seen_at == kept.last_seen_at == FIRST
    assert kept.gone_at is None
    assert [version.number for version in kept.versions] == [1]
    assert kept.versions[0].first_seen_at == kept.versions[0].last_seen_at == FIRST
    # every field of the posting comes back, the answer of the source included
    assert kept.current == posting
    assert kept.current.content_hash == posting.content_hash


def test_a_posting_is_read_back_as_it_was_given(store: Store) -> None:
    """Nothing is lost on the way: no place, no date, an offset, a nested answer."""
    paris: timezone = timezone(offset=timedelta(hours=1))
    posting: Posting = a_posting(
        place=None,
        published_at=datetime(2026, 12, 1, 10, 30, tzinfo=paris),
        updated_at=None,
        text="<p>Café « Ünïcode » ☕ and a\nline break</p>",
        raw={
            "id": 4012,
            "tags": ["a", None, 1.5, True],
            "nested": {"deep": {"er": []}},
        },
    )
    keep(store, posting, at=FIRST)
    read: Posting = only(store).current
    assert read == posting
    assert read.place is None
    assert read.updated_at is None
    # the same moment, whatever the offset it is written with
    assert read.published_at == datetime(2026, 12, 1, 9, 30, tzinfo=UTC)
    assert read.raw == posting.raw


# a posting seen again


def test_a_posting_collected_twice_is_kept_once(store: Store) -> None:
    keep(store, a_posting(), at=FIRST)
    assert keep(store, a_posting(), at=SECOND) == Figures(
        read=1, new=0, changed=0, gone=0, back=0
    )
    kept: Kept = only(store)
    assert kept.first_seen_at == FIRST
    assert kept.last_seen_at == SECOND
    assert len(kept.versions) == 1
    assert kept.versions[0].first_seen_at == FIRST
    assert kept.versions[0].last_seen_at == SECOND


def test_what_moves_without_the_content_makes_no_version(store: Store) -> None:
    """The dates and the answer as it came are not what a person reads (ADR-0014):
    the version stays the one that was first read.
    """
    first: Posting = a_posting()
    keep(store, first, at=FIRST)
    moved: Posting = a_posting(
        updated_at=datetime(2026, 12, 19, 7, 0, tzinfo=UTC),
        raw={"id": 4012, "views": 250},
    )
    assert moved.content_hash == first.content_hash
    assert keep(store, moved, at=SECOND).changed == 0
    kept: Kept = only(store)
    assert len(kept.versions) == 1
    assert kept.current == first


# a posting that changed


def test_a_posting_that_changed_keeps_its_history(store: Store) -> None:
    first: Posting = a_posting()
    second: Posting = a_posting(title="Senior Backend Engineer, Fleet Telemetry")
    keep(store, first, at=FIRST)
    keep(store, first, at=SECOND)
    assert keep(store, second, at=THIRD) == Figures(
        read=1, new=0, changed=1, gone=0, back=0
    )
    kept: Kept = only(store)
    assert [version.number for version in kept.versions] == [1, 2]
    assert [version.posting for version in kept.versions] == [first, second]
    # the first content was shown until the second run, the second since the third
    assert (kept.versions[0].first_seen_at, kept.versions[0].last_seen_at) == (
        FIRST,
        SECOND,
    )
    assert (kept.versions[1].first_seen_at, kept.versions[1].last_seen_at) == (
        THIRD,
        THIRD,
    )
    assert (kept.first_seen_at, kept.last_seen_at) == (FIRST, THIRD)
    assert kept.current == second


@pytest.mark.parametrize(
    argnames="changes",
    argvalues=[
        {"title": "Platform Engineer"},
        {"place": "Remote - EU"},
        {"place": None},
        {"url": "https://jobs.example.com/acmerobotics/4012-platform"},
        {"text": "<p>Robots report what they do. You build what answers.</p>"},
    ],
    ids=["the title", "the place", "no place any more", "the address", "the text"],
)
def test_each_field_a_person_reads_makes_a_version_when_it_changes(
    store: Store, changes: dict[str, str | None]
) -> None:
    keep(store, a_posting(), at=FIRST)
    assert keep(store, a_posting(**changes), at=SECOND).changed == 1
    assert len(only(store).versions) == 2


def test_a_content_that_comes_back_is_a_version_again(store: Store) -> None:
    """The history says what the source showed and when, not which contents exist."""
    first: Posting = a_posting()
    second: Posting = a_posting(place="Remote - EU")
    keep(store, first, at=FIRST)
    keep(store, second, at=SECOND)
    assert keep(store, first, at=THIRD).changed == 1
    assert [version.posting for version in only(store).versions] == [
        first,
        second,
        first,
    ]


# a posting that is gone, and one that is back


def test_a_posting_the_source_no_longer_returns_is_marked_as_gone(
    store: Store,
) -> None:
    stays: Posting = a_posting()
    leaves: Posting = a_posting(source_id="4013", title="Robotics Field Technician")
    keep(store, stays, leaves, at=FIRST)
    assert keep(store, stays, at=SECOND) == Figures(
        read=1, new=0, changed=0, gone=1, back=0
    )
    first, second = store.kept(company=ACME)
    assert (first.source_id, first.gone_at, first.last_seen_at) == (
        "4012",
        None,
        SECOND,
    )
    # it is still kept, with the last moment it was seen and the one it was missed
    assert (second.source_id, second.gone_at, second.last_seen_at) == (
        "4013",
        SECOND,
        FIRST,
    )
    assert second.current == leaves


def test_a_posting_that_is_gone_is_counted_once(store: Store) -> None:
    keep(store, a_posting(), at=FIRST)
    assert keep(store, at=SECOND).gone == 1
    assert keep(store, at=THIRD) == Figures(read=0, new=0, changed=0, gone=0, back=0)
    assert only(store).gone_at == SECOND


def test_an_answer_with_nothing_in_it_marks_every_posting_as_gone(
    store: Store,
) -> None:
    """A board that closed looks like this, and so would a board read in part: the
    store keeps the whole answer it is given.
    """
    keep(store, a_posting(), a_posting(source_id="4013"), at=FIRST)
    assert keep(store, at=SECOND) == Figures(read=0, new=0, changed=0, gone=2, back=0)
    assert [kept.gone_at for kept in store.kept(company=ACME)] == [SECOND, SECOND]


def test_a_posting_that_is_back_is_the_same_posting_and_no_longer_gone(
    store: Store,
) -> None:
    keep(store, a_posting(), at=FIRST)
    keep(store, at=SECOND)
    assert keep(store, a_posting(), at=THIRD) == Figures(
        read=1, new=0, changed=0, gone=0, back=1
    )
    kept: Kept = only(store)
    assert kept.gone_at is None
    assert (kept.first_seen_at, kept.last_seen_at) == (FIRST, THIRD)
    assert len(kept.versions) == 1
    assert (kept.versions[0].first_seen_at, kept.versions[0].last_seen_at) == (
        FIRST,
        THIRD,
    )


def test_a_posting_that_is_back_with_another_content_is_both(store: Store) -> None:
    keep(store, a_posting(), at=FIRST)
    keep(store, at=SECOND)
    assert keep(store, a_posting(place="Remote - EU"), at=THIRD) == Figures(
        read=1, new=0, changed=1, gone=0, back=1
    )
    assert len(only(store).versions) == 2


def test_the_figures_of_an_answer_add_up(store: Store) -> None:
    keep(
        store,
        a_posting(source_id="1"),
        a_posting(source_id="2"),
        a_posting(source_id="3"),
        a_posting(source_id="4"),
        at=FIRST,
    )
    keep(store, a_posting(source_id="1"), a_posting(source_id="2"), at=SECOND)
    assert keep(
        store,
        a_posting(source_id="1"),
        a_posting(source_id="2", title="Another Title"),
        a_posting(source_id="3"),
        a_posting(source_id="5"),
        a_posting(source_id="6"),
        at=THIRD,
    ) == Figures(read=5, new=2, changed=1, gone=0, back=1)
    assert [kept.source_id for kept in store.kept(company=ACME)] == list("123456")
    assert [kept.gone_at for kept in store.kept(company=ACME)] == [
        None,
        None,
        None,
        SECOND,
        None,
        None,
    ]


# whose posting it is


def test_two_companies_do_not_share_an_identifier(store: Store) -> None:
    """A posting is one of its company: the same number at another one is another
    posting, and an answer of one says nothing of the other.
    """
    keep(store, a_posting(), at=FIRST)
    keep(store, a_posting(company="Globex Analytics"), at=FIRST, company=GLOBEX)
    assert keep(store, at=SECOND, company=GLOBEX).gone == 1
    assert only(store).gone_at is None
    assert only(store, company=GLOBEX).gone_at == SECOND
    assert only(store, company=GLOBEX).current.company == "Globex Analytics"


def test_a_company_read_with_other_settings_is_another_source(store: Store) -> None:
    """A company that moves to another board is read there from the start: what was
    kept of the first board stays as it was.
    """
    moved: Company = Company(
        name="Acme Robotics", connector="fake", settings={"board": "acme-careers"}
    )
    keep(store, a_posting(), at=FIRST)
    assert keep(store, a_posting(), at=SECOND, company=moved).new == 1
    assert only(store).last_seen_at == FIRST
    assert only(store).gone_at is None
    assert only(store, company=moved).first_seen_at == SECOND


def test_the_settings_of_a_company_are_the_same_in_any_order(store: Store) -> None:
    one: Company = Company(
        name="Acme Robotics",
        connector="fake",
        settings={"site": "acme", "instance": "eu"},
    )
    other: Company = Company(
        name="Acme Robotics",
        connector="fake",
        settings={"instance": "eu", "site": "acme"},
    )
    keep(store, a_posting(), at=FIRST, company=one)
    assert keep(store, a_posting(), at=SECOND, company=other).new == 0
    assert only(store, company=one) == only(store, company=other)


# an answer that is not kept


def test_an_answer_that_cannot_be_kept_leaves_the_store_as_it_was(
    store: Store,
) -> None:
    keep(store, a_posting(), at=FIRST)
    before: Sequence[Kept] = store.kept(company=ACME)
    run: int = store.start_run(at=SECOND)
    with pytest.raises(expected_exception=ValueError, match="twice"):
        store.keep(
            run=run,
            company=ACME,
            postings=[a_posting(source_id="4013"), a_posting(source_id="4013")],
            at=SECOND,
        )
    with pytest.raises(expected_exception=ValueError, match="Globex Analytics"):
        store.keep(
            run=run,
            company=ACME,
            postings=[a_posting(company="Globex Analytics")],
            at=SECOND,
        )
    with pytest.raises(expected_exception=ValueError, match="time zone"):
        store.keep(
            run=run,
            company=ACME,
            postings=[a_posting()],
            at=SECOND.replace(tzinfo=None),
        )
    assert store.kept(company=ACME) == before
    # the run can still keep the answer once it is one
    assert store.keep(
        run=run, company=ACME, postings=[a_posting()], at=SECOND
    ) == Figures(read=1, new=0, changed=0, gone=0, back=0)


def test_an_answer_for_a_run_that_does_not_exist_is_refused_and_nothing_is_kept(
    store: Store,
) -> None:
    with pytest.raises(expected_exception=StoreError):
        store.keep(run=99, company=ACME, postings=[a_posting()], at=FIRST)
    assert list(store.kept(company=ACME)) == []


def test_a_run_keeps_one_answer_for_a_company(store: Store) -> None:
    run: int = store.start_run(at=FIRST)
    store.keep(run=run, company=ACME, postings=[a_posting()], at=FIRST)
    with pytest.raises(expected_exception=StoreError):
        store.keep(run=run, company=ACME, postings=[], at=FIRST)
    # the second answer changed nothing: the posting is not gone
    assert only(store).gone_at is None
    with pytest.raises(expected_exception=StoreError):
        store.keep_failure(
            run=run,
            company=ACME,
            error=SourceUnavailableError(
                source="fake", company="Acme Robotics", reason="no answer in time"
            ),
            at=FIRST,
        )


# a source that failed


def test_a_source_that_failed_changes_nothing_of_its_postings(store: Store) -> None:
    """No posting is gone because its source did not answer."""
    keep(store, a_posting(), at=FIRST)
    before: Sequence[Kept] = store.kept(company=ACME)
    run: int = store.start_run(at=SECOND)
    store.keep_failure(
        run=run,
        company=ACME,
        error=UnexpectedAnswerError(
            source="fake", company="Acme Robotics", reason="posting 3: no title"
        ),
        at=SECOND,
    )
    store.finish_run(run=run, at=SECOND)
    assert store.kept(company=ACME) == before
    assert keep(store, a_posting(), at=THIRD) == Figures(
        read=1, new=0, changed=0, gone=0, back=0
    )


def test_a_source_may_fail_before_anything_of_it_was_ever_kept(store: Store) -> None:
    run: int = store.start_run(at=FIRST)
    store.keep_failure(
        run=run,
        company=ACME,
        error=SourceUnavailableError(
            source="fake", company="Acme Robotics", reason="no answer in time"
        ),
        at=FIRST,
    )
    assert list(store.kept(company=ACME)) == []


# a company that is not read, run after run


def fail(store: Store, *, at: datetime, company: Company = ACME) -> None:
    """One run that could not read one company."""
    run: int = store.start_run(at=at)
    store.keep_failure(
        run=run,
        company=company,
        error=SourceUnavailableError(
            source="fake", company=company.name, reason="no answer in time"
        ),
        at=at,
    )
    store.finish_run(run=run, at=at)


def test_a_company_no_run_asked_for_has_no_streak(store: Store) -> None:
    assert store.streak(company=ACME) is None


def test_a_company_whose_last_answer_was_kept_has_no_streak(store: Store) -> None:
    keep(store, a_posting(), at=FIRST)
    assert store.streak(company=ACME) is None
    fail(store, at=SECOND)
    keep(store, a_posting(), at=THIRD)
    assert store.streak(company=ACME) is None


def test_a_company_that_was_never_read_counts_its_failures(store: Store) -> None:
    fail(store, at=FIRST)
    assert store.streak(company=ACME) == Streak(runs=1, last_read_at=None)
    fail(store, at=SECOND)
    assert store.streak(company=ACME) == Streak(runs=2, last_read_at=None)


def test_the_failures_are_counted_since_the_last_answer_that_was_kept(
    store: Store,
) -> None:
    fail(store, at=FIRST)
    keep(store, a_posting(), at=SECOND)
    keep(store, a_posting(), at=THIRD)
    fail(store, at=FOURTH)
    fail(store, at=FOURTH + timedelta(days=1))
    fail(store, at=FOURTH + timedelta(days=2))
    assert store.streak(company=ACME) == Streak(runs=3, last_read_at=THIRD)


def test_an_answer_with_nothing_in_it_is_an_answer_that_was_kept(store: Store) -> None:
    """A board with no posting was read: it is not a source that fails."""
    fail(store, at=FIRST)
    keep(store, at=SECOND)
    assert store.streak(company=ACME) is None


def test_the_streak_of_a_company_is_its_own(store: Store) -> None:
    moved: Company = Company(
        name="Acme Robotics", connector="fake", settings={"board": "acme-careers"}
    )
    keep(store, a_posting(), at=FIRST)
    fail(store, at=SECOND, company=GLOBEX)
    fail(store, at=THIRD, company=GLOBEX)
    fail(store, at=THIRD, company=moved)
    assert store.streak(company=ACME) is None
    assert store.streak(company=GLOBEX) == Streak(runs=2, last_read_at=None)
    assert store.streak(company=moved) == Streak(runs=1, last_read_at=None)


def test_an_answer_the_store_did_not_keep_is_a_failure_like_another(
    store: Store,
) -> None:
    """A run keeps why it has no postings for a company, whoever failed: the source,
    or the store itself.
    """
    keep(store, a_posting(), at=FIRST)
    run: int = store.start_run(at=SECOND)
    store.keep_failure(
        run=run,
        company=ACME,
        error=StoreError(reason="the postings of Acme Robotics were not kept"),
        at=SECOND,
    )
    assert store.streak(company=ACME) == Streak(runs=1, last_read_at=FIRST)
    assert only(store).gone_at is None


# the runs


def test_the_runs_are_numbered_in_the_order_they_start(store: Store) -> None:
    first: int = store.start_run(at=FIRST)
    second: int = store.start_run(at=SECOND)
    assert second > first
    store.finish_run(run=second, at=SECOND + timedelta(minutes=1))
    store.finish_run(run=first, at=SECOND + timedelta(minutes=2))


def test_a_run_reads_several_companies(store: Store) -> None:
    run: int = store.start_run(at=FIRST)
    assert store.keep(run=run, company=ACME, postings=[a_posting()], at=FIRST).new == 1
    assert (
        store.keep(
            run=run,
            company=GLOBEX,
            postings=[a_posting(company="Globex Analytics")],
            at=FIRST + timedelta(seconds=2),
        ).new
        == 1
    )
    store.finish_run(run=run, at=FIRST + timedelta(seconds=3))


def test_a_run_that_does_not_exist_cannot_be_closed(store: Store) -> None:
    with pytest.raises(expected_exception=StoreError):
        store.finish_run(run=99, at=FIRST)


def test_a_run_starts_at_a_moment_that_says_its_time_zone(store: Store) -> None:
    with pytest.raises(expected_exception=ValueError, match="time zone"):
        store.start_run(at=FIRST.replace(tzinfo=None))


def test_a_run_ends_at_a_moment_that_says_its_time_zone(store: Store) -> None:
    run: int = store.start_run(at=FIRST)
    with pytest.raises(expected_exception=ValueError, match="time zone"):
        store.finish_run(run=run, at=FIRST.replace(tzinfo=None))


def test_a_source_fails_at_a_moment_that_says_its_time_zone(store: Store) -> None:
    run: int = store.start_run(at=FIRST)
    failed: SourceUnavailableError = SourceUnavailableError(
        source="fake", company="Acme Robotics", reason="no answer in time"
    )
    with pytest.raises(expected_exception=ValueError, match="time zone"):
        store.keep_failure(
            run=run, company=ACME, error=failed, at=FIRST.replace(tzinfo=None)
        )
