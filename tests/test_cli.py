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
from hustleops.cli import main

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
