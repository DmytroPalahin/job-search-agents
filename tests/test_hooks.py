"""The hooks of .pre-commit-config.yaml keep promises that no run of a hook checks.

What git starts and when, what the hooks read, and when the tests run: a hook that
no longer starts fails nothing, it just stops checking.
"""

from pathlib import Path
import re

import pytest

from tools import ROOT

HOOKS: Path = ROOT / ".pre-commit-config.yaml"
# the lines of one hook: its `- id:`, then what follows up to the next hook
HOOK = r"- id: {name}\n(?: +(?!- id:).*\n)*?"
# a file a test reads by its name: ROOT / "tools" / "project.py"
READ: re.Pattern[str] = re.compile(pattern=r'ROOT((?: / "[^"]+")+)')
# what a build writes is never in a commit
BUILT: set[str] = {"dist"}


def hooks() -> str:
    return HOOKS.read_text(encoding="utf-8")


def pattern_of(name: str) -> re.Pattern[str]:
    """The `files` pattern of a hook: the files that start it."""
    found: re.Match[str] | None = re.search(
        pattern=HOOK.format(name=name) + r" +files: (\S+)\n", string=hooks()
    )
    assert found, f"the hook `{name}` has no `files` pattern"
    return re.compile(pattern=found[1])


def test_git_runs_the_hooks_of_a_commit_of_its_message_and_of_a_push() -> None:
    """`pre-commit install` sets up the hook types of this line, and no other."""
    assert re.search(
        pattern=r"^default_install_hook_types: \[pre-commit, commit-msg, pre-push\]$",
        string=hooks(),
        flags=re.MULTILINE,
    )


def test_the_message_of_a_commit_is_checked_when_it_is_written() -> None:
    assert re.search(
        pattern=HOOK.format(name="commit-msg") + r" +stages: \[commit-msg\]\n",
        string=hooks(),
    )


def test_the_tests_run_before_a_push_not_before_each_commit() -> None:
    """The whole suite takes time: a commit stays fast, and CI runs it again."""
    assert re.search(
        pattern=HOOK.format(name="pytest") + r" +stages: \[pre-push\]\n",
        string=hooks(),
    )


def test_the_size_of_every_tracked_file_is_checked() -> None:
    """Without --enforce-all the hook reads the files a commit adds: none in CI."""
    assert re.search(
        pattern=r"- id: check-added-large-files\n(?: +#.*\n)* +args: \[.*--enforce-all.*\]",
        string=hooks(),
    )


def test_the_tests_run_before_a_push_that_changes_a_file_they_read() -> None:
    """The pytest hook starts on files of its pattern: a file a test reads is one."""
    started: re.Pattern[str] = pattern_of(name="pytest")
    read: set[str] = set()
    for test in sorted((ROOT / "tests").glob(pattern="*.py")):
        for written in READ.findall(string=test.read_text(encoding="utf-8")):
            read.add("/".join(re.findall(pattern=r'"([^"]+)"', string=written)))
    # a file this search does not find is not checked: it has to find those this test
    # reads
    assert {"tests", ".pre-commit-config.yaml", "Makefile"} <= read
    for name in sorted(read):
        if name.split(sep="/")[0] in BUILT:
            continue
        path: Path = ROOT / name
        assert path.exists(), name
        assert started.search(string=f"{name}/" if path.is_dir() else name), name


@pytest.mark.parametrize(argnames="folder", argvalues=["src", "tools", "tests"])
def test_the_tests_run_before_a_push_that_changes_the_code(folder: str) -> None:
    """The package and the tools are imported, not read by a path of a test."""
    assert (ROOT / folder).is_dir()
    assert pattern_of(name="pytest").search(string=f"{folder}/file.py")


def test_the_changelog_is_checked_when_it_changes() -> None:
    started: re.Pattern[str] = pattern_of(name="changelog")
    assert started.search(string="CHANGELOG.md")
    assert started.search(string="tools/changelog.py")
    assert not started.search(string="docs/CHANGELOG.md")
