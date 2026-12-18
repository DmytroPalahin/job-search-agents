"""Collection: a run reads each company of a watchlist and keeps what its source shows.

The step is tested on its two ports: a source that answers from a script and the store
in memory (`tests/fakes.py`), which keeps the promises of PostgreSQL
(`tests/test_store.py`). The command that runs the step on the connectors and on a
database is in `tests/test_cli_collect.py`.
"""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING

import pytest

from hustleops.domain.errors import (
    SourceError,
    SourceRefusedError,
    SourceUnavailableError,
    StoreError,
    UnexpectedAnswerError,
    UnknownCompanyError,
)
from hustleops.domain.history import Figures, Streak
from hustleops.domain.watchlist import Company
from hustleops.pipeline.collect import MANY_GONE, Collected, Outcome, collect, utc_now
from tests.fakes import ACME, Clock, FakeSource, MemoryStore, a_posting

if TYPE_CHECKING:
    from collections.abc import Sequence
    from datetime import datetime

    from hustleops.domain.posting import Posting

GLOBEX: Company = Company(
    name="Globex Analytics", connector="fake", settings={"board": "globexanalytics"}
)
INITECH: Company = Company(
    name="Initech Cloud", connector="fake", settings={"board": "initechcloud"}
)
WATCHED: list[Company] = [ACME, GLOBEX, INITECH]
NEW: Figures = Figures(read=1, new=1, changed=0, gone=0, back=0)
DAY = 86_400.0


def postings_of(company: Company, *source_ids: str, **changes: str) -> list[Posting]:
    """Invented postings of a company, one per identifier."""
    return [
        a_posting(company=company.name, source_id=source_id, **changes)
        for source_id in source_ids
    ]


def everyone_answers() -> dict[str, Sequence[Posting] | SourceError]:
    """A script in which each of the three companies shows one posting."""
    return {company.name: postings_of(company, "1") for company in WATCHED}


def not_answering(company: Company) -> SourceUnavailableError:
    return SourceUnavailableError(
        source="fake", company=company.name, reason="no answer in 10 s"
    )


class World:
    """What a run is given: a source, a store and a clock, and the run itself."""

    def __init__(
        self,
        *,
        answers: dict[str, Sequence[Posting] | SourceError] | None = None,
        store: MemoryStore | None = None,
    ) -> None:
        self.source: FakeSource = FakeSource(answers=answers or everyone_answers())
        self.store: MemoryStore = store or MemoryStore()
        self.clock: Clock = Clock()

    def run(self, *companies: Company) -> Collected:
        """One run, a day after the one before."""
        collected: Collected = collect(
            companies=companies or WATCHED,
            sources={"fake": self.source},
            store=self.store,
            now=self.clock.now,
        )
        self.clock.time += DAY
        return collected


class RefusingStore(MemoryStore):
    """A store that refuses the answers of some companies, as a database refuses a
    text it cannot hold, and may refuse to say so too.
    """

    def __init__(self, *refused: Company, also_the_failure: bool = False) -> None:
        super().__init__()
        self.refused: set[str] = {company.name for company in refused}
        self.also_the_failure: bool = also_the_failure

    def keep(
        self, *, run: int, company: Company, postings: Sequence[Posting], at: datetime
    ) -> Figures:
        if company.name in self.refused:
            raise StoreError(reason=f"the postings of {company.name} were not kept")
        return super().keep(run=run, company=company, postings=postings, at=at)

    def keep_failure(
        self,
        *,
        run: int,
        company: Company,
        error: SourceError | StoreError,
        at: datetime,
    ) -> None:
        if self.also_the_failure:
            raise StoreError(reason="the database is gone")
        super().keep_failure(run=run, company=company, error=error, at=at)


class UnopenedStore(MemoryStore):
    """A store that opens no run."""

    def start_run(self, *, at: datetime) -> int:
        raise StoreError(reason=f"the run of {at:%H:%M} was not opened")


class UnclosedStore(MemoryStore):
    """A store that keeps a run and does not close it."""

    def finish_run(self, *, run: int, at: datetime) -> None:
        raise StoreError(reason=f"run {run} was not closed at {at:%H:%M}")


# a run that reads everything


def test_a_run_asks_each_company_once_in_the_order_of_the_watchlist() -> None:
    world: World = World()
    collected: Collected = world.run()
    assert world.source.asked == WATCHED
    assert [outcome.company for outcome in collected.outcomes] == WATCHED


def test_a_run_keeps_the_postings_of_each_company_and_says_what_it_changed() -> None:
    world: World = World()
    collected: Collected = world.run()
    assert [outcome.figures for outcome in collected.outcomes] == [NEW, NEW, NEW]
    assert collected.unread == ()
    assert collected.store_failed is False
    for company in WATCHED:
        assert [kept.source_id for kept in world.store.kept(company=company)] == ["1"]
        assert world.store.kept(company=company)[0].current.company == company.name


def test_a_run_has_its_number_and_the_moment_it_started() -> None:
    world: World = World()
    first: Collected = world.run()
    second: Collected = world.run()
    assert (first.run, second.run) == (1, 2)
    assert first.started_at == Clock.START
    assert second.started_at == Clock.START + timedelta(days=1)


def test_a_run_is_opened_and_closed_in_the_store() -> None:
    world: World = World()
    world.run()
    assert world.store.runs[1].started_at == Clock.START
    assert world.store.runs[1].finished_at == Clock.START


def test_the_next_run_says_what_changed_since_the_one_before() -> None:
    world: World = World(answers={ACME.name: postings_of(ACME, "1", "2", "3")})
    world.run(ACME)
    world.source.answers[ACME.name] = [
        *postings_of(ACME, "1"),
        *postings_of(ACME, "2", title="Another Title"),
        *postings_of(ACME, "4"),
    ]
    (outcome,) = world.run(ACME).outcomes
    assert outcome.figures == Figures(read=3, new=1, changed=1, gone=1, back=0)
    world.source.answers[ACME.name] = postings_of(ACME, "1", "3")
    (outcome,) = world.run(ACME).outcomes
    assert outcome.figures == Figures(read=2, new=0, changed=0, gone=2, back=1)


def test_a_run_reads_the_companies_it_is_given_and_no_other() -> None:
    world: World = World()
    collected: Collected = world.run(GLOBEX)
    assert world.source.asked == [GLOBEX]
    assert [outcome.company for outcome in collected.outcomes] == [GLOBEX]
    assert list(world.store.kept(company=ACME)) == []


def test_the_moment_of_a_run_is_the_one_of_the_clock_unless_one_is_given() -> None:
    before: datetime = utc_now()
    collected: Collected = collect(
        companies=[ACME],
        sources={"fake": FakeSource(answers=everyone_answers())},
        store=MemoryStore(),
    )
    assert before <= collected.started_at <= utc_now()
    assert collected.started_at.utcoffset() == timedelta(0)


# a source that fails


def test_a_source_that_fails_does_not_stop_the_others() -> None:
    world: World = World(
        answers=everyone_answers() | {GLOBEX.name: not_answering(GLOBEX)}
    )
    collected: Collected = world.run()
    assert world.source.asked == WATCHED
    first, second, third = collected.outcomes
    assert (first.figures, third.figures) == (NEW, NEW)
    assert second.figures is None
    assert (second.failed, second.error, second.reason) == (
        "source",
        "SourceUnavailableError",
        "no answer in 10 s",
    )
    assert collected.unread == (second,)
    # the source failed, not the store
    assert collected.store_failed is False
    assert len(world.store.kept(company=ACME)) == 1
    assert len(world.store.kept(company=INITECH)) == 1


@pytest.mark.parametrize(
    argnames="error",
    argvalues=[
        SourceRefusedError,
        SourceUnavailableError,
        UnexpectedAnswerError,
        UnknownCompanyError,
    ],
)
def test_each_error_of_a_source_is_reported_by_its_name_with_its_reason(
    error: type[SourceError],
) -> None:
    world: World = World(
        answers={ACME.name: error(source="fake", company=ACME.name, reason="said why")}
    )
    (outcome,) = world.run(ACME).outcomes
    assert (outcome.failed, outcome.error, outcome.reason) == (
        "source",
        error.__name__,
        "said why",
    )


def test_a_company_the_script_does_not_know_is_reported_like_any_other() -> None:
    world: World = World(answers={ACME.name: postings_of(ACME, "1")})
    first, second = world.run(ACME, GLOBEX).outcomes
    assert first.figures == NEW
    assert second.error == "UnknownCompanyError"


def test_a_failure_is_kept_by_the_store_in_place_of_the_postings() -> None:
    failed: SourceUnavailableError = not_answering(ACME)
    world: World = World(answers={ACME.name: failed})
    world.run(ACME)
    assert world.store.runs[1].outcomes == {world.store.watched(company=ACME): failed}
    assert world.store.runs[1].finished_at is not None


def test_no_posting_is_gone_because_its_source_failed() -> None:
    world: World = World(answers={ACME.name: postings_of(ACME, "1", "2")})
    world.run(ACME)
    world.source.answers[ACME.name] = not_answering(ACME)
    world.run(ACME)
    assert [kept.gone_at for kept in world.store.kept(company=ACME)] == [None, None]
    # and the run after it finds them as they were
    world.source.answers[ACME.name] = postings_of(ACME, "1", "2")
    (outcome,) = world.run(ACME).outcomes
    assert outcome.figures == Figures(read=2, new=0, changed=0, gone=0, back=0)


# a source that fails run after run


def test_a_company_that_is_read_has_no_streak() -> None:
    world: World = World()
    assert [outcome.streak for outcome in world.run().outcomes] == [None, None, None]


def test_a_company_that_was_never_read_says_so() -> None:
    world: World = World(answers={ACME.name: not_answering(ACME)})
    (outcome,) = world.run(ACME).outcomes
    assert outcome.streak == Streak(runs=1, last_read_at=None)


def test_a_company_that_is_not_read_says_for_how_many_runs_and_since_when() -> None:
    """A source that is down is asked again at each run, and the summary of each run
    says how long it has lasted (ADR-0026).
    """
    world: World = World(answers={ACME.name: postings_of(ACME, "1")})
    world.run(ACME)
    world.run(ACME)
    world.source.answers[ACME.name] = not_answering(ACME)
    streaks: list[Streak | None] = [
        world.run(ACME).outcomes[0].streak for _ in range(3)
    ]
    last_read_at: datetime = Clock.START + timedelta(days=1)
    assert streaks == [
        Streak(runs=1, last_read_at=last_read_at),
        Streak(runs=2, last_read_at=last_read_at),
        Streak(runs=3, last_read_at=last_read_at),
    ]
    # the source is asked each time: the run does not give up on it
    assert world.source.asked == [ACME] * 5


def test_a_company_that_is_read_again_starts_from_nothing() -> None:
    world: World = World(answers={ACME.name: not_answering(ACME)})
    world.run(ACME)
    world.run(ACME)
    world.source.answers[ACME.name] = postings_of(ACME, "1")
    assert world.run(ACME).outcomes[0].streak is None
    world.source.answers[ACME.name] = not_answering(ACME)
    assert world.run(ACME).outcomes[0].streak == Streak(
        runs=1, last_read_at=Clock.START + timedelta(days=2)
    )


def test_a_run_that_did_not_ask_for_a_company_does_not_count_in_its_streak() -> None:
    world: World = World(
        answers=everyone_answers() | {GLOBEX.name: not_answering(GLOBEX)}
    )
    world.run(GLOBEX)
    world.run(ACME)
    world.run(ACME, INITECH)
    assert world.run(GLOBEX).outcomes[0].streak == Streak(runs=2, last_read_at=None)


# a store that fails


def test_an_answer_the_store_refuses_does_not_stop_the_others() -> None:
    world: World = World(store=RefusingStore(GLOBEX))
    collected: Collected = world.run()
    first, second, third = collected.outcomes
    assert (first.figures, third.figures) == (NEW, NEW)
    assert (second.failed, second.error, second.reason) == (
        "store",
        "StoreError",
        "the postings of Globex Analytics were not kept",
    )
    assert collected.unread == (second,)
    assert collected.store_failed is True
    # the store that refused the postings kept that it did, and counts it
    assert second.streak == Streak(runs=1, last_read_at=None)
    assert isinstance(
        world.store.runs[1].outcomes[world.store.watched(company=GLOBEX)], StoreError
    )


def test_a_store_that_keeps_nothing_any_more_is_said_for_each_company() -> None:
    """The run goes to its end and says what it could not do: it does not crash on
    the second failure.
    """
    world: World = World(store=RefusingStore(*WATCHED, also_the_failure=True))
    collected: Collected = world.run()
    assert [outcome.failed for outcome in collected.outcomes] == ["store"] * 3
    assert [outcome.streak for outcome in collected.outcomes] == [None] * 3
    assert collected.store_failed is True


def test_a_failure_of_a_source_the_store_cannot_keep_is_still_reported() -> None:
    world: World = World(
        answers={ACME.name: not_answering(ACME)},
        store=RefusingStore(also_the_failure=True),
    )
    (outcome,) = world.run(ACME).outcomes
    assert (outcome.failed, outcome.error) == ("source", "SourceUnavailableError")
    assert outcome.streak is None


def test_a_run_that_cannot_be_opened_reads_nothing_and_raises() -> None:
    world: World = World(store=UnopenedStore())
    with pytest.raises(expected_exception=StoreError, match="was not opened"):
        world.run()
    assert world.source.asked == []


def test_a_run_that_cannot_be_closed_says_so_with_what_it_read() -> None:
    world: World = World(store=UnclosedStore())
    collected: Collected = world.run()
    assert [outcome.figures for outcome in collected.outcomes] == [NEW, NEW, NEW]
    assert collected.not_closed == "run 1 was not closed at 08:00"
    assert collected.store_failed is True
    assert collected.unread == ()


# a board that shrinks


@pytest.mark.parametrize(
    argnames=("figures", "shrank"),
    argvalues=[
        (Figures(read=5, new=0, changed=0, gone=5, back=0), True),
        (Figures(read=0, new=0, changed=0, gone=5, back=0), True),
        (Figures(read=30, new=3, changed=0, gone=40, back=2), True),
        (Figures(read=6, new=0, changed=0, gone=5, back=0), False),
        (Figures(read=0, new=0, changed=0, gone=4, back=0), False),
        (Figures(read=12, new=12, changed=0, gone=5, back=0), True),
        (Figures(read=50, new=2, changed=5, gone=1, back=0), False),
        (Figures(read=0, new=0, changed=0, gone=0, back=0), False),
    ],
    ids=[
        "half of ten",
        "all of five",
        "more than half of many",
        "less than half",
        "all of four",
        "every posting replaced",
        "a usual day",
        "an empty board that stays empty",
    ],
)
def test_a_board_that_loses_half_of_its_postings_at_once_is_pointed_at(
    figures: Figures, *, shrank: bool
) -> None:
    """At least five postings, and half or more of those the source showed: a board
    read in part would look the same.
    """
    assert MANY_GONE == 5
    assert Outcome(company=ACME, figures=figures).shrank is shrank


def test_a_company_that_was_not_read_did_not_shrink() -> None:
    outcome: Outcome = Outcome(
        company=ACME, failed="source", error="SourceUnavailableError", reason="no"
    )
    assert outcome.shrank is False


def test_a_board_that_shrinks_is_kept_all_the_same() -> None:
    world: World = World(
        answers={ACME.name: postings_of(ACME, "1", "2", "3", "4", "5", "6")}
    )
    world.run(ACME)
    world.source.answers[ACME.name] = postings_of(ACME, "1")
    (outcome,) = world.run(ACME).outcomes
    assert outcome.figures == Figures(read=1, new=0, changed=0, gone=5, back=0)
    assert outcome.shrank is True
    assert [kept.gone_at is not None for kept in world.store.kept(company=ACME)] == [
        False,
        True,
        True,
        True,
        True,
        True,
    ]
