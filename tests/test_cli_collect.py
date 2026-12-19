"""`hustleops collect`: the command, run on the example watchlist.

The command is given what a person gives it: the watchlist of `conf/example/`, the
address of a database, its options. In place of the network, each source shows the
board of its company in the example, from the invented answers of `tests/answers/`
(ADR-0018); the database is one the tests created (ADR-0025). What the step does with a source or a store that fails is in
`tests/test_collect.py`, on doubles; here is what a person sees, and what the database
holds afterwards.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import json
import re
from typing import TYPE_CHECKING

import httpx2
import pytest

from hustleops import cli
from hustleops.cli import main, summary
from hustleops.domain.history import Figures, Streak
from hustleops.domain.watchlist import Company
from hustleops.pipeline.collect import Collected, Outcome
from tests.boards import a_board
from tests.fakes import Hosts, Reply, Routes, example_company, recorded
from tools import ROOT

if TYPE_CHECKING:
    from pathlib import Path

    from hustleops.adapters.postgres.store import PostgresStore

EXAMPLE: Path = ROOT / "conf" / "example"
DATABASE = "HUSTLEOPS_DATABASE_URL"
FOLDER = "HUSTLEOPS_CONFIG_DIR"
# the host each connector asks for the company of the example, in the order of the
# watchlist: a host of the source, or the career site of the company
HOSTS: dict[str, str] = {
    "greenhouse": "boards-api.greenhouse.io",
    "lever": "api.lever.co",
    "ashby": "api.ashbyhq.com",
    "smartrecruiters": "api.smartrecruiters.com",
    "recruitee": "vandelay-health-example.recruitee.com",
    "teamtailor": "wonka-energy-example.teamtailor.com",
}
ACME: Company = example_company(connector="greenhouse")
GLOBEX: Company = example_company(connector="lever")
INITECH: Company = example_company(connector="ashby")
HOOLI: Company = example_company(connector="smartrecruiters")
VANDELAY: Company = example_company(connector="recruitee")
WONKA: Company = example_company(connector="teamtailor")
DAY = 86_400.0
STARTED: datetime = datetime(2026, 12, 18, 8, 0, tzinfo=UTC)
# the seconds that pass while each company of the example is read: the client lets
# one pass between two requests to one host, and the clock of the tests moves when
# it waits. The first three are asked one address each; SmartRecruiters a list and
# two postings, Recruitee and Teamtailor the rules of a site and then its postings
WAITED: dict[str, int] = {
    "Acme Robotics": 0,
    "Globex Analytics": 0,
    "Initech Cloud": 0,
    "Hooli Freight": 2,
    "Vandelay Health": 3,
    "Wonka Energy": 4,
}
# how long a run of the whole example lasts
A_RUN: timedelta = timedelta(seconds=4)
# what the first run of the example prints
FIRST_RUN: list[str] = [
    "run 1, started 2026-12-18 08:00 UTC: 6 of 6 companies read",
    "",
    "company           connector        read  new  changed  gone  back",
    "Acme Robotics     greenhouse          2    2        0     0     0",
    "Globex Analytics  lever               2    2        0     0     0",
    "Initech Cloud     ashby               2    2        0     0     0",
    "Hooli Freight     smartrecruiters     2    2        0     0     0",
    "Vandelay Health   recruitee           2    2        0     0     0",
    "Wonka Energy      teamtailor          2    2        0     0     0",
    "total                                12   12        0     0     0",
]


def answer(*, connector: str, case: str = "usual") -> Reply:
    """What a source answers: one of its invented answers."""
    return Reply(body=recorded(connector=connector, case=case))


@pytest.fixture
def network(monkeypatch: pytest.MonkeyPatch) -> Hosts:
    """The example watchlist, and the six sources answering as they usually do:
    each at the addresses its connector asks, the rules of a site among them.

    The command builds its client and reads the time by two names of its module:
    the tests give it a client on a script, and a clock that stands still.
    """
    hosts: Hosts = Hosts(
        replies={host: Routes(a_board(name).replies()) for name, host in HOSTS.items()}
    )
    monkeypatch.setattr(target=cli, name="HttpClient", value=hosts.client)
    monkeypatch.setattr(target=cli, name="utc_now", value=hosts.clock.now)
    monkeypatch.setenv(name=FOLDER, value=str(EXAMPLE))
    monkeypatch.delenv(name=DATABASE, raising=False)
    return hosts


@pytest.fixture
def database(
    monkeypatch: pytest.MonkeyPatch,
    migrated_database: str,
    postgres_store: PostgresStore,
) -> PostgresStore:
    """A database of the tests at the schema of the package, with nothing kept, named
    to the command as a person names theirs; and a store to read what it holds.
    """
    monkeypatch.setenv(name=DATABASE, value=migrated_database)
    return postgres_store


def printed(capsys: pytest.CaptureFixture[str]) -> tuple[list[str], str]:
    """What the command wrote: the lines of its output, and its error output."""
    captured = capsys.readouterr()
    return captured.out.splitlines(), captured.err


def readme_shows() -> list[list[str]]:
    """What README.md shows the command printing: the lines under each
    `$ … hustleops collect` of a console block.
    """
    readme: str = (ROOT / "README.md").read_text(encoding="utf-8")
    blocks: list[str] = re.findall(
        pattern=r"```console\n\$ [^\n]*hustleops collect\n(.*?)```",
        string=readme,
        flags=re.DOTALL,
    )
    return [block.splitlines() for block in blocks]


# the example watchlist, against the invented answers


def test_collect_reads_the_example_watchlist_and_prints_what_it_kept(
    network: Hosts, database: PostgresStore, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(argv=["collect"]) == 0
    assert printed(capsys) == (FIRST_RUN, "")
    # each source was asked what its connector documents for the company of the
    # example, once: one address, or the rules of a site, a list and its postings
    assert [
        [str(request.url) for request in script.requests]
        for script in network.scripts.values()
    ] == [a_board(name).asked for name in HOSTS]
    assert [len(script.requests) for script in network.scripts.values()] == [
        1,
        1,
        1,
        3,
        2,
        2,
    ]


def test_what_collect_read_is_in_the_database(
    network: Hosts, database: PostgresStore
) -> None:
    assert main(argv=["collect"]) == 0
    assert [kept.source_id for kept in database.kept(company=ACME)] == [
        "4012001",
        "4012002",
    ]
    for company in (ACME, GLOBEX, INITECH, HOOLI, VANDELAY, WONKA):
        postings = database.kept(company=company)
        assert len(postings) == 2
        assert {kept.current.company for kept in postings} == {company.name}
        assert {kept.current.source for kept in postings} == {company.connector}
        # each company at the moment its answer was whole
        assert {kept.first_seen_at for kept in postings} == {
            STARTED + timedelta(seconds=WAITED[company.name])
        }
        assert all(kept.current.raw for kept in postings)


def test_the_run_is_in_the_database_with_its_figures(
    network: Hosts, database: PostgresStore
) -> None:
    assert main(argv=["collect"]) == 0
    assert database.connection.execute(
        "SELECT id, started_at, finished_at FROM run"
    ).fetchall() == [(1, STARTED, STARTED + A_RUN)]
    assert database.connection.execute(
        """
        SELECT company.name, read, new, changed, gone, back, error, reason
        FROM run_source
        JOIN source ON source.id = run_source.source_id
        JOIN company ON company.id = source.company_id
        ORDER BY company.name
        """
    ).fetchall() == [
        ("Acme Robotics", 2, 2, 0, 0, 0, None, None),
        ("Globex Analytics", 2, 2, 0, 0, 0, None, None),
        ("Hooli Freight", 2, 2, 0, 0, 0, None, None),
        ("Initech Cloud", 2, 2, 0, 0, 0, None, None),
        ("Vandelay Health", 2, 2, 0, 0, 0, None, None),
        ("Wonka Energy", 2, 2, 0, 0, 0, None, None),
    ]


def test_a_second_run_finds_nothing_new_and_a_third_what_changed(
    network: Hosts, database: PostgresStore, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(argv=["collect"]) == 0
    network.clock.time += DAY
    assert main(argv=["collect"]) == 0
    network.clock.time += DAY
    # the board of Acme Robotics now shows one other posting, the one of Initech
    # Cloud nothing, and Globex Analytics rewrote a title
    changed = json.loads(recorded(connector="lever", case="usual"))
    changed[0]["text"] = "Another Title"
    network.answer(
        host=HOSTS["greenhouse"], reply=answer(connector="greenhouse", case="no-place")
    )
    network.answer(host=HOSTS["lever"], reply=Reply(body=json.dumps(changed).encode()))
    network.answer(host=HOSTS["ashby"], reply=answer(connector="ashby", case="empty"))
    printed(capsys)
    assert main(argv=["collect"]) == 0
    assert printed(capsys) == (
        [
            "run 3, started 2026-12-20 08:00 UTC: 6 of 6 companies read",
            "",
            "company           connector        read  new  changed  gone  back",
            "Acme Robotics     greenhouse          1    1        0     2     0",
            "Globex Analytics  lever               2    0        1     0     0",
            "Initech Cloud     ashby               0    0        0     2     0",
            "Hooli Freight     smartrecruiters     2    0        0     0     0",
            "Vandelay Health   recruitee           2    0        0     0     0",
            "Wonka Energy      teamtailor          2    0        0     0     0",
            "total                                 9    1        1     4     0",
        ],
        "",
    )
    # collected three times, a posting is kept once, and the one that changed
    # keeps its history
    lever = database.kept(company=GLOBEX)
    assert [len(kept.versions) for kept in lever] == [2, 1]
    assert [version.posting.title for version in lever[0].versions][1] == (
        "Another Title"
    )
    # the second run started a day after the first one ended, the third a day
    # after the second
    assert lever[0].versions[0].last_seen_at == STARTED + A_RUN + timedelta(days=1)
    assert [kept.gone_at for kept in database.kept(company=INITECH)] == [
        STARTED + 2 * A_RUN + timedelta(days=2)
    ] * 2


def test_one_client_serves_the_whole_run(
    network: Hosts, database: PostgresStore
) -> None:
    """The client is what keeps the pause between two requests to one host."""
    assert main(argv=["collect"]) == 0
    assert network.clients == 1


# a source that fails


def test_a_source_that_fails_is_reported_and_the_postings_of_the_others_are_kept(
    network: Hosts, database: PostgresStore, capsys: pytest.CaptureFixture[str]
) -> None:
    network.answer(host=HOSTS["lever"], reply=Reply(status=403))
    assert main(argv=["collect"]) == 1
    assert printed(capsys) == (
        [
            "run 1, started 2026-12-18 08:00 UTC: 5 of 6 companies read",
            "",
            "company           connector        read  new  changed  gone  back",
            "Acme Robotics     greenhouse          2    2        0     0     0",
            (
                "Globex Analytics  lever            not read: SourceRefusedError: the "
                "source asks for a login or forbids (403)"
            ),
            "                                   not read for 1 run in a row, never read",
            "Initech Cloud     ashby               2    2        0     0     0",
            "Hooli Freight     smartrecruiters     2    2        0     0     0",
            "Vandelay Health   recruitee           2    2        0     0     0",
            "Wonka Energy      teamtailor          2    2        0     0     0",
            "total                                10   10        0     0     0",
        ],
        "",
    )
    assert len(database.kept(company=ACME)) == 2
    assert len(database.kept(company=INITECH)) == 2
    assert list(database.kept(company=GLOBEX)) == []
    assert database.connection.execute(
        "SELECT error, reason FROM run_source WHERE error IS NOT NULL"
    ).fetchall() == [
        ("SourceRefusedError", "the source asks for a login or forbids (403)")
    ]


def test_a_source_that_fails_run_after_run_says_for_how_long(
    network: Hosts, database: PostgresStore, capsys: pytest.CaptureFixture[str]
) -> None:
    """It is asked again at each run, and the summary counts (ADR-0026)."""
    assert main(argv=["collect"]) == 0
    for _ in range(3):
        network.clock.time += DAY
        network.answer(
            host=HOSTS["ashby"], reply=httpx2.ConnectError(message="refused")
        )
        printed(capsys)
        assert main(argv=["collect"]) == 1
    lines, errors = printed(capsys)
    assert lines[0] == "run 4, started 2026-12-21 08:00 UTC: 5 of 6 companies read"
    assert lines[5].startswith(
        "Initech Cloud     ashby            not read: SourceUnavailableError: "
    )
    assert lines[6] == (
        "                                   not read for 3 runs in a row, "
        "last read on 2026-12-18 08:00 UTC"
    )
    assert errors == ""
    # its postings are as the last answer left them: none is gone
    assert [kept.gone_at for kept in database.kept(company=INITECH)] == [None, None]
    assert {kept.last_seen_at for kept in database.kept(company=INITECH)} == {STARTED}


def test_an_answer_with_an_unreadable_posting_is_reported_and_keeps_nothing(
    network: Hosts, database: PostgresStore, capsys: pytest.CaptureFixture[str]
) -> None:
    """The answer is refused whole (ADR-0020): the summary names the posting."""
    assert main(argv=["collect"]) == 0
    broken = json.loads(recorded(connector="greenhouse", case="usual"))
    del broken["jobs"][1]["title"]
    network.answer(
        host=HOSTS["greenhouse"], reply=Reply(body=json.dumps(broken).encode())
    )
    printed(capsys)
    assert main(argv=["collect"]) == 1
    lines, _ = printed(capsys)
    assert lines[3] == (
        "Acme Robotics     greenhouse       not read: UnexpectedAnswerError: "
        "posting 2 (id 4012002): title: this key is missing"
    )
    assert [kept.gone_at for kept in database.kept(company=ACME)] == [None, None]


def test_a_board_that_loses_most_of_its_postings_is_pointed_at(
    network: Hosts, database: PostgresStore, capsys: pytest.CaptureFixture[str]
) -> None:
    board = json.loads(recorded(connector="greenhouse", case="usual"))
    board["jobs"] = [board["jobs"][0] | {"id": 4012100 + number} for number in range(6)]
    network.answer(
        host=HOSTS["greenhouse"], reply=Reply(body=json.dumps(board).encode())
    )
    assert main(argv=["collect", "--source", "greenhouse"]) == 0
    board["jobs"] = board["jobs"][:1]
    network.answer(
        host=HOSTS["greenhouse"], reply=Reply(body=json.dumps(board).encode())
    )
    printed(capsys)
    # the postings are kept and marked as gone, and the run is one that read all
    assert main(argv=["collect", "--source", "greenhouse"]) == 0
    assert printed(capsys) == (
        [
            "run 2, started 2026-12-18 08:00 UTC: 1 of 1 company read",
            "",
            "company        connector   read  new  changed  gone  back",
            "Acme Robotics  greenhouse     1    0        0     5     0",
            (
                "                           warning: 5 of the 6 postings it showed are "
                "gone at once"
            ),
            "total                         1    0        0     5     0",
        ],
        "",
    )


# the options


def test_collect_reads_one_company_by_its_name_whatever_its_capitals(
    network: Hosts, database: PostgresStore, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(argv=["collect", "--company", "globex analytics"]) == 0
    lines, _ = printed(capsys)
    assert lines[0] == "run 1, started 2026-12-18 08:00 UTC: 1 of 1 company read"
    assert [line.split(sep="  ")[0] for line in lines[3:]] == [
        "Globex Analytics",
        "total",
    ]
    assert network.scripts[HOSTS["greenhouse"]].requests == []
    assert network.scripts[HOSTS["ashby"]].requests == []
    assert list(database.kept(company=ACME)) == []


def test_collect_reads_the_companies_of_the_connectors_it_is_given(
    network: Hosts, database: PostgresStore, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(argv=["collect", "--source", "ashby", "--source", "greenhouse"]) == 0
    lines, _ = printed(capsys)
    # in the order of the watchlist, not in the one of the options
    assert [line.split(sep="  ")[0] for line in lines[3:]] == [
        "Acme Robotics",
        "Initech Cloud",
        "total",
    ]
    assert network.scripts[HOSTS["lever"]].requests == []


def test_several_companies_can_be_named(
    network: Hosts, database: PostgresStore, capsys: pytest.CaptureFixture[str]
) -> None:
    assert (
        main(
            argv=["collect", "--company", "Initech Cloud", "--company", "Acme Robotics"]
        )
        == 0
    )
    lines, _ = printed(capsys)
    assert lines[0].endswith("2 of 2 companies read")


def test_a_company_the_watchlist_does_not_have_is_asked_wrong(
    network: Hosts, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(argv=["collect", "--company", "Umbrella"]) == 2
    assert printed(capsys) == (
        [],
        "hustleops: the watchlist has no company named Umbrella\n",
    )


def test_options_that_leave_no_company_to_read_are_asked_wrong(
    network: Hosts, capsys: pytest.CaptureFixture[str]
) -> None:
    assert (
        main(argv=["collect", "--company", "Acme Robotics", "--source", "lever"]) == 2
    )
    assert printed(capsys) == (
        [],
        "hustleops: no company of the watchlist is left to read with these options\n",
    )


def test_a_connector_the_package_does_not_have_is_an_error_of_usage(
    network: Hosts, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(expected_exception=SystemExit) as left:
        main(argv=["collect", "--source", "workday"])
    assert left.value.code == 2
    assert "argument --source: invalid choice: 'workday'" in capsys.readouterr().err


def test_collect_says_what_it_does_and_what_it_answers_in_its_help(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(expected_exception=SystemExit) as left:
        main(argv=["collect", "--help"])
    assert left.value.code == 0
    shown: str = " ".join(capsys.readouterr().out.split())
    assert "--company NAME" in shown
    assert "--source CONNECTOR" in shown
    assert "ashby, greenhouse, lever, recruitee, smartrecruiters, teamtailor" in shown
    assert DATABASE in shown
    assert "exit codes: 0 every company was read; 1 at least one was not;" in shown


# a run that does not happen


def test_a_watchlist_that_is_refused_is_printed_with_its_lines_and_nothing_is_read(
    network: Hosts,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (tmp_path / "watchlist.toml").write_text(
        data=(
            "[[companies]]\n"
            'name = "Acme Robotics"\n'
            'conector = "greenhouse"\n'
            "\n"
            "[[companies]]\n"
            'name = "Globex Analytics"\n'
            'connector = "workday"\n'
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv(name=FOLDER, value=str(tmp_path))
    assert main(argv=["collect"]) == 2
    lines, errors = printed(capsys)
    assert lines == []
    # one line per problem, as the file and the line: nothing is put before it, and
    # the connector nobody wrote is said in the same reading as the key written wrong
    assert errors.splitlines() == [
        f"{tmp_path}/watchlist.toml:1: connector: this key is missing",
        f"{tmp_path}/watchlist.toml:3: conector: this key is not known here",
        (
            f"{tmp_path}/watchlist.toml:7: connector: the package has no connector of "
            "this name; it has ashby, greenhouse, lever, recruitee, smartrecruiters, "
            "teamtailor"
        ),
    ]
    assert network.clients == 0


def test_a_folder_without_a_watchlist_says_where_to_find_an_example(
    network: Hosts,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv(name=FOLDER, value=str(tmp_path))
    assert main(argv=["collect"]) == 2
    assert printed(capsys) == (
        [],
        (
            f"{tmp_path}/watchlist.toml: there is no such file; "
            "conf/example/ holds one to start from\n"
        ),
    )


def test_collect_without_the_address_of_a_database_is_asked_wrong(
    network: Hosts, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(argv=["collect"]) == 2
    assert printed(capsys) == (
        [],
        f"hustleops: {DATABASE} is not set: it is the address of the database\n",
    )
    assert network.clients == 0


def test_a_database_nobody_answers_at_stops_the_run_before_a_source_is_asked(
    network: Hosts, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv(
        name=DATABASE, value="postgresql://someone:a-secret-word@127.0.0.1:1/nothing"
    )
    assert main(argv=["collect"]) == 3
    lines, errors = printed(capsys)
    assert lines == []
    assert errors.startswith("hustleops: the database cannot be reached: ")
    assert "a-secret-word" not in errors
    assert network.clients == 0


def test_a_database_that_is_behind_stops_the_run_and_names_the_command(
    network: Hosts,
    monkeypatch: pytest.MonkeyPatch,
    empty_database: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """`collect` never changes the schema by itself (ADR-0023)."""
    monkeypatch.setenv(name=DATABASE, value=empty_database)
    assert main(argv=["collect"]) == 3
    lines, errors = printed(capsys)
    assert lines == []
    assert errors.startswith(
        "hustleops: the database is behind this version of the package "
    )
    assert errors.endswith("run `hustleops migrate`\n")
    assert network.clients == 0


def test_an_answer_the_database_refuses_is_reported_and_the_others_are_kept(
    network: Hosts, database: PostgresStore, capsys: pytest.CaptureFixture[str]
) -> None:
    """PostgreSQL keeps no text with a zero byte: the company is not kept, the run
    goes on, and the exit code says that the database refused.
    """
    board = json.loads(recorded(connector="lever", case="usual"))
    board[0]["text"] = "A Title\x00 With A Zero Byte"
    network.answer(host=HOSTS["lever"], reply=Reply(body=json.dumps(board).encode()))
    assert main(argv=["collect"]) == 3
    lines, errors = printed(capsys)
    assert lines[0] == "run 1, started 2026-12-18 08:00 UTC: 5 of 6 companies read"
    assert lines[4].startswith(
        "Globex Analytics  lever            not kept: StoreError: the postings of "
        "Globex Analytics were not kept: "
    )
    assert lines[5] == (
        "                                   not read for 1 run in a row, never read"
    )
    assert errors == ""
    assert len(database.kept(company=ACME)) == 2
    assert len(database.kept(company=INITECH)) == 2
    assert list(database.kept(company=GLOBEX)) == []


def test_a_run_the_database_does_not_close_is_said_after_what_it_read(
    network: Hosts,
    database: PostgresStore,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Here the clock goes back before the run ends, which the database refuses: the
    postings are kept, the summary is printed, and the exit code is the one of the
    database.
    """
    moments = iter([STARTED] * 7 + [STARTED - timedelta(hours=1)])
    monkeypatch.setattr(target=cli, name="utc_now", value=lambda: next(moments))
    assert main(argv=["collect"]) == 3
    lines, errors = printed(capsys)
    assert lines == FIRST_RUN
    assert errors.startswith("hustleops: run 1 was not closed: ")
    assert len(database.kept(company=ACME)) == 2


# the summary, for runs no source of the tests makes


def a_run(*outcomes: Outcome, not_closed: str | None = None) -> Collected:
    return Collected(
        run=12, started_at=STARTED, outcomes=outcomes, not_closed=not_closed
    )


def test_the_summary_is_as_wide_as_its_longest_name_and_its_largest_figure() -> None:
    long: Company = Company(
        name="Vandelay Industries Import Export", connector="greenhouse"
    )
    assert summary(
        collected=a_run(
            Outcome(
                company=long,
                figures=Figures(read=12345, new=1234, changed=0, gone=7, back=10),
            ),
            Outcome(
                company=GLOBEX,
                figures=Figures(read=5, new=0, changed=123456789, gone=0, back=0),
            ),
        )
    ) == [
        "run 12, started 2026-12-18 08:00 UTC: 2 of 2 companies read",
        "",
        "company                            connector    read   new    changed  gone  back",
        "Vandelay Industries Import Export  greenhouse  12345  1234          0     7    10",
        "Globex Analytics                   lever           5     0  123456789     0     0",
        "total                                          12350  1234  123456789     7    10",
    ]


def test_the_summary_says_when_a_company_was_last_read_in_utc() -> None:
    paris: datetime = datetime(2026, 12, 15, 9, 30, tzinfo=UTC) + timedelta(hours=1)
    lines: list[str] = summary(
        collected=a_run(
            Outcome(
                company=ACME,
                failed="source",
                error="SourceUnavailableError",
                reason="no answer in 10 s",
                streak=Streak(runs=4, last_read_at=paris),
            )
        )
    )
    assert lines == [
        "run 12, started 2026-12-18 08:00 UTC: 0 of 1 company read",
        "",
        "company        connector   read  new  changed  gone  back",
        "Acme Robotics  greenhouse  not read: SourceUnavailableError: no answer in 10 s",
        (
            "                           not read for 4 runs in a row, "
            "last read on 2026-12-15 10:30 UTC"
        ),
        "total                         0    0        0     0     0",
    ]


def test_the_summary_says_what_failed_without_the_history_the_store_did_not_give() -> (
    None
):
    lines: list[str] = summary(
        collected=a_run(
            Outcome(
                company=ACME,
                failed="store",
                error="StoreError",
                reason="the database is gone",
            )
        )
    )
    assert lines[3:] == [
        "Acme Robotics  greenhouse  not kept: StoreError: the database is gone",
        "total                         0    0        0     0     0",
    ]


# the documents


def test_the_readme_shows_what_the_command_prints(
    network: Hosts, database: PostgresStore, capsys: pytest.CaptureFixture[str]
) -> None:
    """The two runs README.md shows are run here: the first of the example, then the
    fourth, the second in a row that one source refuses.
    """
    shown: list[list[str]] = readme_shows()
    assert len(shown) == 2
    assert main(argv=["collect"]) == 0
    assert printed(capsys)[0] == shown[0] == FIRST_RUN
    network.clock.time += DAY
    assert main(argv=["collect"]) == 0
    network.answer(host=HOSTS["lever"], reply=Reply(status=403))
    for _ in range(2):
        network.clock.time += DAY
        printed(capsys)
        assert main(argv=["collect"]) == 1
    assert printed(capsys)[0] == shown[1]
