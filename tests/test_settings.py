"""The settings: the tokens of the environment, and the two private files.

A private file is written by hand, so it will be written wrong: the refusal must say
which file, which line and why, for every mistake at once. And what is private must
stay out of the repository: the tests read no real file, the examples are invented and
pass the validation of a real one, and git leaves the private folder out.
"""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import tomllib
from typing import TYPE_CHECKING, Any

import pytest

from hustleops.adapters.sources import CONNECTORS
from hustleops.domain.watchlist import Company, Watchlist
from hustleops.settings import (
    CONFIG_DIR_VARIABLE,
    TOKEN_VARIABLES,
    Settings,
    SettingsError,
    read_profile,
    read_settings,
    read_watchlist,
    syntax_problem,
    table_lines,
)
from tools import ROOT

if TYPE_CHECKING:
    from collections.abc import Callable

    from hustleops.domain.profile import Profile
    from hustleops.settings import Problem

GIT: str | None = shutil.which(cmd="git")
EXAMPLES: Path = ROOT / "conf" / "example"

# an invented watchlist, with the number of each line: a test changes one of them
WATCHLIST = """\
# the companies of a test
[[companies]]
name = "Acme Robotics"
connector = "greenhouse"
settings = { board = "acme-robotics-example" }

[[companies]]
name = "Globex Analytics"
connector = "lever"

[companies.settings]
site = "globex-analytics-example"
"""
PROFILE = """\
wants = [
    "a data engineering job",
    "Lyon, or remote from France",
]
refuses = ["an internship"]
experience = '''
Seven years of data engineering.
'''
"""
# a refusal as a test writes it: the line, the key from there, the reason
type Refusal = tuple[int | None, str, str]


def with_line(text: str, number: int, line: str) -> str:
    """A text with one of its lines written otherwise: the others keep their number."""
    lines: list[str] = text.splitlines()
    lines[number - 1] = line
    return "\n".join(lines) + "\n"


def refusals(
    *, read: Callable[..., Any], text: str, folder: Path, name: str = "private.toml"
) -> list[Refusal]:
    """What a file with this text is refused for."""
    path: Path = folder / name
    path.write_text(data=text, encoding="utf-8")
    with pytest.raises(expected_exception=SettingsError) as refused:
        read(path=path)
    assert refused.value.path == path
    return [
        (problem.line, problem.where, problem.reason)
        for problem in refused.value.problems
    ]


def test_the_tokens_come_from_the_environment() -> None:
    environment: dict[str, str] = {
        "ANTHROPIC_API_KEY": "a-key-of-a-test",
        "HUSTLEOPS_TELEGRAM_TOKEN": "a-bot-of-a-test",
        "HUSTLEOPS_NOTION_TOKEN": "a-tracker-of-a-test",
        "HUSTLEOPS_DATABASE_URL": "postgresql://tester:a-password@localhost/test",
    }
    settings: Settings = read_settings(environment=environment)
    read: dict[str, str] = {
        TOKEN_VARIABLES[name]: token.get_secret_value()
        for name, token in settings.tokens
        if token is not None
    }
    assert read == environment


def test_a_token_is_never_printed() -> None:
    """Not in a message, a log or a traceback: only the code that asks for it by
    name gets its value.
    """
    environment: dict[str, str] = {
        variable: f"the-secret-of-{variable}" for variable in TOKEN_VARIABLES.values()
    }
    settings: Settings = read_settings(environment=environment)
    for printed in (str(settings), repr(settings), settings.model_dump_json()):
        assert "the-secret-of" not in printed
        assert "**********" in printed


def test_a_token_that_is_not_set_is_none_and_one_left_empty_too() -> None:
    """A copy of .env.example that was not filled in gives no token, not an empty one."""
    settings: Settings = read_settings(
        environment={"ANTHROPIC_API_KEY": "", "HUSTLEOPS_CONFIG_DIR": ""}
    )
    assert settings.tokens.model_dump() == dict.fromkeys(TOKEN_VARIABLES)
    assert settings.config_dir == Path("conf/local")


def test_a_variable_the_settings_do_not_know_is_left_alone() -> None:
    settings: Settings = read_settings(
        environment={"HUSTLEOPS_TELEGRAM": "not the name", "PATH": "/usr/bin"}
    )
    assert settings == read_settings(environment={})


def test_the_environment_of_the_process_is_read_when_none_is_given(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    for variable in TOKEN_VARIABLES.values():
        monkeypatch.delenv(name=variable, raising=False)
    monkeypatch.setenv(name="HUSTLEOPS_NOTION_TOKEN", value="a-tracker-of-a-test")
    monkeypatch.setenv(name=CONFIG_DIR_VARIABLE, value=str(tmp_path))
    settings: Settings = read_settings()
    assert settings.config_dir == tmp_path
    assert settings.tokens.anthropic_api_key is None
    assert settings.tokens.notion_token is not None
    assert settings.tokens.notion_token.get_secret_value() == "a-tracker-of-a-test"


def test_the_private_files_are_looked_for_in_conf_local() -> None:
    settings: Settings = read_settings(environment={})
    assert settings.watchlist_path == Path("conf/local/watchlist.toml")
    assert settings.profile_path == Path("conf/local/profile.toml")


def test_a_variable_names_another_folder(monkeypatch: pytest.MonkeyPatch) -> None:
    settings: Settings = read_settings(
        environment={CONFIG_DIR_VARIABLE: "/etc/hustleops"}
    )
    assert settings.watchlist_path == Path("/etc/hustleops/watchlist.toml")
    assert settings.profile_path == Path("/etc/hustleops/profile.toml")

    monkeypatch.setenv(name="HOME", value="/home/someone")
    home: Settings = read_settings(environment={CONFIG_DIR_VARIABLE: "~/hustleops"})
    assert home.config_dir == Path("/home/someone/hustleops")


def test_the_settings_read_the_files_of_their_folder(tmp_path: Path) -> None:
    (tmp_path / "watchlist.toml").write_text(data=WATCHLIST, encoding="utf-8")
    (tmp_path / "profile.toml").write_text(data=PROFILE, encoding="utf-8")
    settings: Settings = read_settings(environment={CONFIG_DIR_VARIABLE: str(tmp_path)})
    assert settings.watchlist() == read_watchlist(path=tmp_path / "watchlist.toml")
    assert settings.profile() == read_profile(path=tmp_path / "profile.toml")


def test_a_watchlist_is_read(tmp_path: Path) -> None:
    path: Path = tmp_path / "watchlist.toml"
    path.write_text(data=WATCHLIST, encoding="utf-8")
    watchlist: Watchlist = read_watchlist(path=path)
    assert watchlist.companies == (
        Company(
            name="Acme Robotics",
            connector="greenhouse",
            settings={"board": "acme-robotics-example"},
        ),
        Company(
            name="Globex Analytics",
            connector="lever",
            settings={"site": "globex-analytics-example"},
        ),
    )


def test_a_profile_is_read(tmp_path: Path) -> None:
    path: Path = tmp_path / "profile.toml"
    path.write_text(data=PROFILE, encoding="utf-8")
    profile: Profile = read_profile(path=path)
    assert profile.wants == ("a data engineering job", "Lyon, or remote from France")
    assert profile.refuses == ("an internship",)
    assert profile.experience == "Seven years of data engineering.\n"


@pytest.mark.parametrize(argnames="read", argvalues=[read_watchlist, read_profile])
def test_a_file_that_does_not_exist_is_refused_by_its_name(
    read: Callable[..., Any], tmp_path: Path
) -> None:
    with pytest.raises(expected_exception=SettingsError) as refused:
        read(path=tmp_path / "nowhere.toml")
    assert str(refused.value) == (
        f"{tmp_path / 'nowhere.toml'}: there is no such file; "
        "conf/example/ holds one to start from"
    )


def test_a_file_that_cannot_be_read_is_refused(tmp_path: Path) -> None:
    """A folder under the name of the file, or bytes that are not UTF-8."""
    folder: Path = tmp_path / "watchlist.toml"
    folder.mkdir()
    with pytest.raises(expected_exception=SettingsError) as refused:
        read_watchlist(path=folder)
    assert [(problem.line, problem.where) for problem in refused.value.problems] == [
        (None, "")
    ]
    assert refused.value.problems[0].reason.startswith("cannot be read: ")

    binary: Path = tmp_path / "profile.toml"
    binary.write_bytes(data=b"wants = [\xff]\n")
    with pytest.raises(expected_exception=SettingsError) as refused:
        read_profile(path=binary)
    assert refused.value.problems[0].reason.startswith("cannot be read: ")
    assert str(refused.value).startswith(f"{binary}: cannot be read: ")


@pytest.mark.parametrize(
    argnames=("text", "line", "reason"),
    argvalues=[
        (
            with_line(WATCHLIST, 4, 'connector "greenhouse"'),
            4,
            "Expected '=' after a key in a key/value pair, at column 11",
        ),
        (
            with_line(WATCHLIST, 9, "connector = lever"),
            9,
            "Invalid value, at column 13",
        ),
        (
            WATCHLIST + '\n[[companies]]\nname = """Initech Cloud\n',
            15,
            "Unterminated string, at the end of the file",
        ),
    ],
    ids=["no equals sign", "a text without quotes", "a text never closed"],
)
def test_a_file_that_is_not_toml_is_refused_with_the_line_where_it_stops(
    text: str, line: int, reason: str, tmp_path: Path
) -> None:
    found: list[Refusal] = refusals(read=read_watchlist, text=text, folder=tmp_path)
    assert [(problem[0], problem[2]) for problem in found] == [(line, reason)]


def test_a_syntax_error_that_does_not_say_where_keeps_its_words() -> None:
    """The line is read in the message of tomllib: a Python that words it otherwise
    must lose the line, not the reason.
    """

    class Reworded(tomllib.TOMLDecodeError):
        def __str__(self) -> str:
            return "Invalid value near the third line"

    problem: Problem = syntax_problem(error=Reworded("Invalid value", "", 0), text="")
    assert (problem.line, problem.where) == (None, "")
    assert problem.reason == "Invalid value near the third line"


@pytest.mark.parametrize(
    argnames=("text", "expected"),
    argvalues=[
        (
            with_line(WATCHLIST, 4, "# no connector"),
            [(2, "connector", "this key is missing")],
        ),
        (
            with_line(WATCHLIST, 9, 'conector = "lever"'),
            [
                (7, "connector", "this key is missing"),
                (9, "conector", "this key is not known here"),
            ],
        ),
        (
            with_line(WATCHLIST, 8, 'name = " "'),
            [(8, "name", "String should have at least 1 character")],
        ),
        (
            with_line(WATCHLIST, 3, "name = 7"),
            [(3, "name", "Input should be a valid string")],
        ),
        (
            with_line(WATCHLIST, 5, "settings = { board = 7 }"),
            [(5, "settings.board", "Input should be a valid string")],
        ),
        (
            with_line(WATCHLIST, 12, "site = 12"),
            [(12, "site", "Input should be a valid string")],
        ),
        (
            with_line(WATCHLIST, 8, 'name = "ACME ROBOTICS"'),
            [(7, "", "ACME ROBOTICS is already the name of company 1")],
        ),
        (
            with_line(WATCHLIST, 1, 'owner = "someone"'),
            [(1, "owner", "this key is not known here")],
        ),
        (
            'companies = ["Acme Robotics"]\n',
            [
                (
                    1,
                    "companies, item 1",
                    "Input should be a valid dictionary or instance of Company",
                )
            ],
        ),
        ("\ncompanies = []\n", [(2, "companies", "at least one is needed")]),
        ("# nothing yet\n", [(None, "companies", "this key is missing")]),
    ],
    ids=[
        "a key that is missing",
        "a key written wrong",
        "a name with nothing in it",
        "a number for a name",
        "a setting that is not text",
        "a setting that is not text, in a table of its own",
        "the same company twice",
        "a key above the companies",
        "companies that are not tables",
        "a list of companies with nothing in it",
        "no company at all",
    ],
)
def test_a_malformed_watchlist_is_refused_with_the_line_and_the_reason(
    text: str, expected: list[Refusal], tmp_path: Path
) -> None:
    assert refusals(read=read_watchlist, text=text, folder=tmp_path) == expected


@pytest.mark.parametrize(
    argnames=("text", "expected"),
    argvalues=[
        (
            with_line(PROFILE, 3, '    "",'),
            [(1, "wants, item 2", "String should have at least 1 character")],
        ),
        (
            with_line(PROFILE, 5, 'refuses = "an internship"'),
            [(5, "refuses", "Input should be a valid tuple")],
        ),
        (
            with_line(PROFILE, 5, 'refusals = ["an internship"]'),
            [(5, "refusals", "this key is not known here")],
        ),
        (
            'wants = ["a job"]\n',
            [(None, "experience", "this key is missing")],
        ),
    ],
    ids=[
        "a wish with nothing in it",
        "one refusal where a list is expected",
        "a key written wrong",
        "no experience",
    ],
)
def test_a_malformed_profile_is_refused_with_the_line_and_the_reason(
    text: str, expected: list[Refusal], tmp_path: Path
) -> None:
    assert refusals(read=read_profile, text=text, folder=tmp_path) == expected


NO_CONNECTOR = (
    "the package has no connector of this name; it has ashby, greenhouse, lever, "
    "recruitee, smartrecruiters, teamtailor"
)


@pytest.mark.parametrize(
    argnames=("text", "expected"),
    argvalues=[
        (
            with_line(WATCHLIST, 4, 'connector = "greenhous"'),
            [(4, "connector", NO_CONNECTOR)],
        ),
        (
            with_line(WATCHLIST, 5, 'settings = { bord = "acme-robotics-example" }'),
            [
                (5, "settings.board", "this key is missing"),
                (5, "settings.bord", "this key is not known here"),
            ],
        ),
        (
            with_line(WATCHLIST, 5, "# no settings"),
            [(2, "settings.board", "this key is missing")],
        ),
        (
            with_line(WATCHLIST, 5, 'settings = { site = "acme-robotics-example" }'),
            [
                (5, "settings.board", "this key is missing"),
                (5, "settings.site", "this key is not known here"),
            ],
        ),
        (
            with_line(WATCHLIST, 12, 'board = "globex-analytics-example"'),
            [
                (11, "site", "this key is missing"),
                (12, "board", "this key is not known here"),
            ],
        ),
        (
            WATCHLIST + 'instance = "us"\n',
            [(13, "instance", "Input should be 'global' or 'eu'")],
        ),
        (
            with_line(
                with_line(WATCHLIST, 4, 'connector = "workday"'),
                9,
                'connector = "Lever"',
            ),
            [(4, "connector", NO_CONNECTOR), (9, "connector", NO_CONNECTOR)],
        ),
    ],
    ids=[
        "a connector the package does not have",
        "a setting written wrong",
        "no settings at all",
        "the settings of another connector",
        "a setting written wrong, in a table of its own",
        "an instance Lever does not have",
        "two companies, two connectors nobody wrote",
    ],
)
def test_a_watchlist_is_held_to_the_connectors_with_the_line_and_the_reason(
    text: str, expected: list[Refusal], tmp_path: Path
) -> None:
    """Said when the file is read, not by a source at the first run."""
    assert refusals(read=read_watchlist, text=text, folder=tmp_path) == expected


def test_a_watchlist_may_say_where_lever_hosts_a_company(tmp_path: Path) -> None:
    path: Path = tmp_path / "watchlist.toml"
    path.write_text(data=WATCHLIST + 'instance = "eu"\n', encoding="utf-8")
    assert read_watchlist(path=path).companies[1].settings == {
        "site": "globex-analytics-example",
        "instance": "eu",
    }


# a key no company has, written between the two companies of the watchlist of the tests
A_KEY_NOBODY_KNOWS = 'careers = "https://careers.acme-robotics.example"'


@pytest.mark.parametrize(
    argnames=("changes", "expected"),
    argvalues=[
        (
            {6: A_KEY_NOBODY_KNOWS, 9: 'connector = "workday"'},
            [
                (6, "careers", "this key is not known here"),
                (9, "connector", NO_CONNECTOR),
            ],
        ),
        (
            {4: 'connector = "greenhous"', 8: "# no name"},
            [(4, "connector", NO_CONNECTOR), (7, "name", "this key is missing")],
        ),
        (
            {4: 'connector = "workday"', 6: A_KEY_NOBODY_KNOWS},
            [
                (4, "connector", NO_CONNECTOR),
                (6, "careers", "this key is not known here"),
            ],
        ),
        (
            {5: 'settings = { site = "acme-robotics-example" }', 9: "connector = 7"},
            [
                (5, "settings.board", "this key is missing"),
                (5, "settings.site", "this key is not known here"),
                (9, "connector", "Input should be a valid string"),
            ],
        ),
    ],
    ids=[
        "a key nobody knows in one company, a connector nobody wrote in the other",
        "a connector nobody wrote in one company, no name in the other",
        "a key nobody knows and a connector nobody wrote, in one company",
        "the settings of another connector in one company, a number in the other",
    ],
)
def test_one_reading_of_a_watchlist_says_what_its_shape_and_its_connectors_refuse(
    changes: dict[int, str], expected: list[Refusal], tmp_path: Path
) -> None:
    """A mistake of the shape does not put off what a connector refuses to the next
    reading: whoever corrects the file reads every line to correct at once.
    """
    text: str = WATCHLIST
    for number, line in changes.items():
        text = with_line(text, number, line)
    assert refusals(read=read_watchlist, text=text, folder=tmp_path) == expected


@pytest.mark.parametrize(
    argnames=("text", "expected"),
    argvalues=[
        (
            with_line(with_line(WATCHLIST, 4, "connector = 7"), 9, "# no connector"),
            [
                (4, "connector", "Input should be a valid string"),
                (7, "connector", "this key is missing"),
            ],
        ),
        (
            with_line(WATCHLIST, 5, 'settings = "acme-robotics-example"'),
            [(5, "settings", "Input should be a valid dictionary")],
        ),
        (
            'companies = ["Acme Robotics"]\n',
            [
                (
                    1,
                    "companies, item 1",
                    "Input should be a valid dictionary or instance of Company",
                )
            ],
        ),
        (
            'companies = "Acme Robotics"\n',
            [(1, "companies", "Input should be a valid tuple")],
        ),
    ],
    ids=[
        "a connector that is not a word, and none",
        "settings that are not a table",
        "a company that is not a table",
        "companies that are not a list",
    ],
)
def test_a_company_that_cannot_be_read_is_said_once_by_the_shape_of_the_file(
    text: str, expected: list[Refusal], tmp_path: Path
) -> None:
    """A connector is asked about a company: where the file writes none that can be
    read, the shape says why, and no connector adds a second line about it.
    """
    assert refusals(read=read_watchlist, text=text, folder=tmp_path) == expected


def test_every_problem_of_a_file_is_reported_at_once_in_the_order_of_the_file(
    tmp_path: Path,
) -> None:
    """Nobody wants to correct a file once per mistake."""
    text: str = with_line(WATCHLIST, 1, 'owner = "someone"')
    text = with_line(text, 4, "connector = 4")
    text = with_line(text, 8, "# no name")
    text = with_line(text, 12, "site = false")
    assert refusals(read=read_watchlist, text=text, folder=tmp_path) == [
        (1, "owner", "this key is not known here"),
        (4, "connector", "Input should be a valid string"),
        (7, "name", "this key is missing"),
        (12, "site", "Input should be a valid string"),
    ]


def test_a_refusal_prints_one_line_per_problem_as_a_compiler_does(
    tmp_path: Path,
) -> None:
    """The file, the line, the key, the reason: an editor jumps to it."""
    path: Path = tmp_path / "watchlist.toml"
    path.write_text(
        data=with_line(WATCHLIST, 9, 'conector = "lever"'), encoding="utf-8"
    )
    with pytest.raises(expected_exception=SettingsError) as refused:
        read_watchlist(path=path)
    assert str(refused.value).splitlines() == [
        f"{path}:7: connector: this key is missing",
        f"{path}:9: conector: this key is not known here",
    ]
    assert refused.value.lines() == str(refused.value).splitlines()


def test_a_line_inside_a_text_is_not_taken_for_a_table_or_a_key(tmp_path: Path) -> None:
    """A text written over several lines may hold anything, a heading included."""
    text: str = (
        "[[companies]]\n"
        'name = "Acme Robotics"\n'
        'notes = """\n'
        "[[companies]]\n"
        'connector = "none"\n'
        '"""\n'
    )
    assert refusals(read=read_watchlist, text=text, folder=tmp_path) == [
        (1, "connector", "this key is missing"),
        (3, "notes", "this key is not known here"),
    ]


def test_the_tables_of_a_document_are_found_by_their_keys() -> None:
    text: str = (
        'title = "above every table"\n'  # 1
        "[owner]\n"  # 2
        '  [owner."home town"] # a comment\n'  # 3
        "[[companies]]\n"  # 4
        'name = "a"\n'  # 5
        "[companies.settings]\n"  # 6
        "[[companies]]\n"  # 7
        "[[companies.offices]]\n"  # 8
        "[[ companies.offices ]]\n"  # 9
        'notes = """\n'  # 10
        "[[companies]]\n"  # 11
        '"""\n'  # 12
        "rooms = [\n"  # 13
        '  ["a room"]\n'  # 14
        "]\n"  # 15
        "[not a heading\n"  # 16
    )
    assert table_lines(text=text) == {
        ("owner",): 2,
        ("owner", "home town"): 3,
        ("companies", 0): 4,
        ("companies", 0, "settings"): 6,
        ("companies", 1): 7,
        ("companies", 1, "offices", 0): 8,
        ("companies", 1, "offices", 1): 9,
    }


def test_the_examples_of_the_repository_pass_the_validation_of_a_real_file() -> None:
    """They are read by the functions that read a private file, not by others."""
    watchlist: Watchlist = read_watchlist(path=EXAMPLES / "watchlist.toml")
    profile: Profile = read_profile(path=EXAMPLES / "profile.toml")
    assert len(watchlist.companies) >= 2
    assert profile.wants
    assert profile.refuses
    assert (
        Settings(
            config_dir=EXAMPLES, tokens=read_settings(environment={}).tokens
        ).watchlist()
        == watchlist
    )


def test_the_examples_say_that_they_are_invented_and_point_at_no_real_board() -> None:
    """An example is copied, then run: what it names at a source must not exist.

    A company is found by a name, or by the host of its career site: the name, and
    the first name of the host, say that they are an example.
    """
    for name in ("watchlist.toml", "profile.toml"):
        text: str = (EXAMPLES / name).read_text(encoding="utf-8")
        assert "This one is invented." in text
        assert f"conf/local/{name}" in text
    watchlist: Watchlist = read_watchlist(path=EXAMPLES / "watchlist.toml")
    for company in watchlist.companies:
        assert company.settings, f"{company.name} has no settings to show"
        for setting in company.settings.values():
            assert setting.partition(".")[0].endswith("-example"), (
                f"{company.name}: {setting}"
            )


def test_the_example_watchlist_shows_every_connector_and_names_its_settings() -> None:
    """A person learns from the example which sources can be read, and with what."""
    watchlist: Watchlist = read_watchlist(path=EXAMPLES / "watchlist.toml")
    assert sorted(company.connector for company in watchlist.companies) == sorted(
        CONNECTORS
    )
    comments: str = "\n".join(
        line
        for line in (EXAMPLES / "watchlist.toml")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.startswith("#")
    )
    for name, connector in CONNECTORS.items():
        assert f"  {name} " in comments, f"{name} is not explained"
        for setting in connector.settings.model_fields:
            assert f"`{setting}`" in comments, f"{name}: {setting} is not explained"


def test_the_example_of_the_environment_names_every_variable_and_no_value() -> None:
    """`.env.example` is the list of the variables: the settings read these, no other."""
    written: list[str] = [
        line
        for line in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#")
    ]
    assert sorted(written) == sorted(
        f"{variable}=" for variable in [*TOKEN_VARIABLES.values(), CONFIG_DIR_VARIABLE]
    )


@pytest.mark.skipif(condition=GIT is None, reason="git is needed")
def test_git_leaves_the_private_files_out_of_the_repository() -> None:
    """What is private is one `git add` away from a public repository: `.gitignore`
    must name it, and the private folder must hold nothing but its placeholder.
    """
    private: list[str] = [
        "conf/local/watchlist.toml",
        "conf/local/profile.toml",
        ".env",
    ]
    ignored: subprocess.CompletedProcess[str] = subprocess.run(
        args=[str(object=GIT), "check-ignore", *private],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert ignored.stdout.split() == private
    tracked: subprocess.CompletedProcess[str] = subprocess.run(
        args=[str(object=GIT), "ls-files", "conf/local", ".env"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert tracked.stdout.split() == ["conf/local/.gitkeep"]
