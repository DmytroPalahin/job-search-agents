"""The Makefile, and the places that name one of its targets.

A document, a workflow or a hook that says `make <target>` must name a target that
exists: a renamed target breaks no command unnoticed.
"""

from pathlib import Path
import re

import pytest

from tools import ROOT

MAKEFILE: Path = ROOT / "Makefile"
# a target with its line of help: `name: prerequisites ## help`
TARGET: re.Pattern[str] = re.compile(
    pattern=r"^(?P<name>[a-z][a-z0-9-]*):.*?(?: ## (?P<help>.+))?$",
    flags=re.MULTILINE,
)
# `make <target>` at the start of a line of commands or of a comment, of a code span,
# or after `&&`
CALL: re.Pattern[str] = re.compile(
    pattern=r"(?:^|^# +|`|&& |run: )make (?P<name>[a-z][a-z0-9-]*)",
    flags=re.MULTILINE,
)
CALLERS: list[Path] = sorted(
    [
        *ROOT.glob(pattern="*.md"),
        *ROOT.glob(pattern="docs/**/*.md"),
        *ROOT.glob(pattern=".github/*.md"),
        *ROOT.glob(pattern=".github/ISSUE_TEMPLATE/*.yml"),
        *ROOT.glob(pattern=".github/workflows/*.yml"),
        ROOT / ".pre-commit-config.yaml",
    ]
)


def targets() -> dict[str, str | None]:
    """Each target of the Makefile, with its line of help."""
    return {
        found["name"]: found["help"]
        for found in TARGET.finditer(string=MAKEFILE.read_text(encoding="utf-8"))
    }


def phony() -> set[str]:
    """The targets of the `.PHONY` line: the ones that are not files."""
    found: re.Match[str] | None = re.search(
        pattern=r"^\.PHONY: (?P<names>(?:.*\\\n)*.*)$",
        string=MAKEFILE.read_text(encoding="utf-8"),
        flags=re.MULTILINE,
    )
    assert found, "the Makefile has no .PHONY line"
    return set(found["names"].replace("\\\n", " ").split())


def test_the_targets_are_read() -> None:
    assert {"help", "setup", "check", "build", "release-check"} <= set(targets())
    assert {"github-settings", "rulesets", "rulesets-check"} <= set(targets())
    assert {"db", "db-stop"} <= set(targets())


def test_every_target_has_a_line_of_help() -> None:
    """`make help` lists the targets that have one: a target without it is hidden."""
    silent: list[str] = [name for name, text in targets().items() if not text]
    assert silent == []


def test_no_target_is_taken_for_a_file() -> None:
    """A target that is not `.PHONY` does nothing once a file has its name: `build`."""
    assert phony() == set(targets())


def test_the_callers_are_found() -> None:
    names: set[str] = {caller.relative_to(ROOT).as_posix() for caller in CALLERS}
    assert {"README.md", "CHANGELOG.md", ".pre-commit-config.yaml"} <= names
    assert {"CONTRIBUTING.md", "docs/ARCHITECTURE.md"} <= names
    assert {".github/workflows/ci.yml", ".github/workflows/release.yml"} <= names


def test_a_call_is_read_where_a_command_is_written() -> None:
    text: str = (
        "Run `make check` first.\n\nmake build   # the wheel\n"
        "make lint && make test\n        run: make coverage COVERAGE_ARGS=x\n"
        "#   make setup      once per clone\n"
        "GNU Make, or to make a change.\n"
    )
    assert [call["name"] for call in CALL.finditer(string=text)] == [
        "check",
        "build",
        "lint",
        "test",
        "coverage",
        "setup",
    ]


@pytest.mark.parametrize(
    argnames="caller",
    argvalues=CALLERS,
    ids=lambda caller: caller.relative_to(ROOT).as_posix(),
)
def test_a_named_target_exists(caller: Path) -> None:
    known: set[str] = set(targets())
    named: set[str] = {
        call["name"]
        for call in CALL.finditer(string=caller.read_text(encoding="utf-8"))
    }
    assert named <= known, f"the Makefile has no target {sorted(named - known)}"


def test_ci_runs_the_commands_a_contributor_runs() -> None:
    """A check that CI writes out itself drifts from the one of the Makefile."""
    workflow: str = (ROOT / ".github" / "workflows" / "ci.yml").read_text(
        encoding="utf-8"
    )
    called: list[str] = [call["name"] for call in CALL.finditer(string=workflow)]
    assert called == ["lint", "commits", "coverage", "build"]


def test_a_release_runs_the_commands_a_maintainer_runs_before_the_tag() -> None:
    """`make release-check` and `make notes` show what the workflow will do."""
    workflow: str = (ROOT / ".github" / "workflows" / "release.yml").read_text(
        encoding="utf-8"
    )
    called: list[str] = [call["name"] for call in CALL.finditer(string=workflow)]
    assert called == ["release-check", "notes", "build"]
