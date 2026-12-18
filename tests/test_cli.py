"""The command line: what `hustleops` prints, and how it is started.

The package has one version, written in pyproject.toml: the command line, the module
and the metadata of the installed package must all say that one.
"""

from importlib.metadata import EntryPoint, entry_points
from pathlib import Path
import runpy
import sys
import tomllib
from typing import Any

import pytest

from hustleops import __version__
from hustleops.adapters.postgres import schema
from hustleops.adapters.postgres.connection import connect
from hustleops.adapters.postgres.store import PostgresStore
from hustleops.cli import main

DATABASE = "HUSTLEOPS_DATABASE_URL"

ROOT: Path = Path(__file__).resolve().parent.parent


def project() -> dict[str, Any]:
    """The `[project]` table of pyproject.toml."""
    with (ROOT / "pyproject.toml").open(mode="rb") as file:
        return tomllib.load(file)["project"]


def test_the_version_is_the_one_of_the_project() -> None:
    """An environment that was not synced after a release would say the former one."""
    assert __version__ == project()["version"]


def test_the_version_is_printed(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(expected_exception=SystemExit) as left:
        main(argv=["--version"])
    assert left.value.code == 0
    assert capsys.readouterr().out == f"hustleops {__version__}\n"


def test_without_a_command_the_help_is_printed(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(argv=[]) == 0
    printed: str = capsys.readouterr().out
    assert printed.startswith("usage: hustleops")
    assert "--version" in printed
    assert "migrate" in printed


def test_an_option_that_does_not_exist_is_an_error_of_usage(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(expected_exception=SystemExit) as left:
        main(argv=["--no-such-option"])
    assert left.value.code == 2
    assert "unrecognized arguments: --no-such-option" in capsys.readouterr().err


def test_the_package_runs_as_a_module(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """`python -m hustleops` is the same command line."""
    monkeypatch.setattr(target=sys, name="argv", value=["hustleops", "--version"])
    with pytest.raises(expected_exception=SystemExit) as left:
        runpy.run_module(mod_name="hustleops", run_name="__main__")
    assert left.value.code == 0
    assert capsys.readouterr().out == f"hustleops {__version__}\n"


def test_the_command_is_installed_with_the_package() -> None:
    """`hustleops` on the command line starts the function the project names."""
    assert project()["scripts"] == {"hustleops": "hustleops.cli:main"}
    installed: list[EntryPoint] = [
        script
        for script in entry_points(group="console_scripts")
        if script.name == "hustleops"
    ]
    assert [script.value for script in installed] == ["hustleops.cli:main"]
    assert installed[0].load() is main


# hustleops migrate


def test_migrate_says_what_it_does_in_its_help(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(expected_exception=SystemExit) as left:
        main(argv=["migrate", "--help"])
    assert left.value.code == 0
    assert DATABASE in capsys.readouterr().out


def test_migrate_without_the_address_of_a_database_is_asked_wrong(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv(name=DATABASE, raising=False)
    assert main(argv=["migrate"]) == 2
    printed = capsys.readouterr()
    assert printed.out == ""
    assert printed.err == (
        f"hustleops: {DATABASE} is not set: it is the address of the database\n"
    )


def test_migrate_on_a_database_nobody_answers_at_says_so_and_hides_the_password(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv(
        name=DATABASE, value="postgresql://someone:a-secret-word@127.0.0.1:1/nothing"
    )
    assert main(argv=["migrate"]) == 3
    printed = capsys.readouterr()
    assert printed.out == ""
    assert printed.err.startswith("hustleops: the database cannot be reached: ")
    assert "a-secret-word" not in printed.err


def test_migrate_applies_what_is_waiting_then_nothing(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    empty_database: str,
) -> None:
    monkeypatch.setenv(name=DATABASE, value=empty_database)
    carried: list[schema.Migration] = schema.migrations()
    count: int = len(carried)
    assert main(argv=["migrate"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        *(f"applied {migration.name}" for migration in carried),
        f"the schema is up to date: {count} of {count} migrations, {count} applied now",
    ]
    # the store opens on it, and a second time changes nothing
    PostgresStore.open(url=empty_database).close()
    assert main(argv=["migrate"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        f"the schema is up to date: {count} of {count} migrations, 0 applied now"
    ]


def test_migrate_refuses_a_database_a_newer_version_made(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    empty_database: str,
) -> None:
    carried: list[schema.Migration] = schema.migrations()
    later: schema.Migration = schema.Migration(
        number=len(carried) + 1,
        name=f"{len(carried) + 1:04d}_of_next_year",
        sql="CREATE TABLE later (id integer);",
    )
    with connect(url=empty_database) as connection:
        schema.migrate(connection=connection, wanted=[*carried, later])
    monkeypatch.setenv(name=DATABASE, value=empty_database)
    assert main(argv=["migrate"]) == 3
    printed = capsys.readouterr()
    assert printed.out == ""
    assert f"the database has migration {later.name}" in printed.err
