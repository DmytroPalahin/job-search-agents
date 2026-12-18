"""`make release-check`, run for real in a repository made for it.

A release tag cannot be moved or deleted: the target that says HEAD can be tagged is the last thing
between a mistake and the number of a version, lost. The repository of a test holds the Makefile and
the tools of this one, and a project of its own: version 1.0.0, released, on `main`.
"""

import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

import pytest

from tools import ROOT

GIT: str | None = shutil.which(cmd="git")
MAKE: str | None = shutil.which(cmd="make")

pytestmark: pytest.MarkDecorator = pytest.mark.skipif(
    condition=GIT is None or MAKE is None, reason="git and make are needed"
)

RELEASED = "1.0.0"
NEXT = "1.1.0"
PROJECT = '[project]\nname = "example"\nversion = "{version}"\n'
CHANGELOG = """# Changelog

## [Unreleased]

## [1.0.0] - 2026-01-01

### Added

- The first release.

[Unreleased]: https://example.com/example/compare/v1.0.0...HEAD
[1.0.0]: https://example.com/example/releases/tag/v1.0.0
"""
ACCEPTED = (
    "✓ HEAD can be tagged v{version}: pyproject.toml, CHANGELOG.md and main agree"
)
NOT_COMMITTED = (
    "✗ pyproject.toml or CHANGELOG.md has changes that are not committed: "
    "a tag names a commit"
)
# what the environment of a hook, or of `make check`, would say to the make and the git of a test
INHERITED: tuple[str, ...] = (
    "MAKEFLAGS",
    "MFLAGS",
    "MAKELEVEL",
    "VERSION",
    "PYTHONPATH",
)


def git(repo: Path, *arguments: str) -> None:
    """Run the git found on PATH in a repository, as someone who signs nothing."""
    identity: list[str] = ["-c", "user.name=Test", "-c", "user.email=test@example.com"]
    subprocess.run(
        args=[str(object=GIT), *identity, "-c", "commit.gpgsign=false", *arguments],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    )


def published(repo: Path) -> None:
    """Commit what the folder holds, and say that `main` of the remote has it."""
    git(repo, "add", "--all")
    git(repo, "commit", "-q", "-m", "chore: a commit of main")
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")


def write_release(repo: Path, version: str) -> None:
    """What the pull request of a release writes: the version, and its section of the changelog."""
    (repo / "pyproject.toml").write_text(
        data=PROJECT.format(version=version), encoding="utf-8"
    )
    changelog: Path = repo / "CHANGELOG.md"
    section: str = f"## [{version}] - 2026-02-01\n\n### Added\n\n- Something new.\n"
    changelog.write_text(
        data=changelog.read_text(encoding="utf-8").replace(
            "## [Unreleased]\n", f"## [Unreleased]\n\n{section}"
        ),
        encoding="utf-8",
    )


def release_check(repo: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    """The target, as a maintainer and the Release workflow run it, with the Python of the tests.

    The Makefile writes the program into a line of shell: quoted, its path may hold a space.
    """
    return subprocess.run(
        args=[
            str(object=MAKE),
            "--no-print-directory",
            "release-check",
            f"PYTHON={shlex.quote(s=sys.executable)}",
            *arguments,
        ],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.fixture
def repository(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A repository on the commit of release 1.0.0, which `main` of its remote has."""
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name=name)  # a hook exports the repository of the commit
    for name in INHERITED:
        monkeypatch.delenv(name=name, raising=False)
    monkeypatch.setenv(name="HOME", value=str(object=tmp_path))
    monkeypatch.setenv(name="GIT_CONFIG_NOSYSTEM", value="1")
    repo: Path = tmp_path / "repo"
    (repo / "tools").mkdir(parents=True)
    shutil.copy(src=ROOT / "Makefile", dst=repo / "Makefile")
    for module in (ROOT / "tools").glob(pattern="*.py"):
        shutil.copy(src=module, dst=repo / "tools" / module.name)
    (repo / "pyproject.toml").write_text(
        data=PROJECT.format(version=RELEASED), encoding="utf-8"
    )
    (repo / "CHANGELOG.md").write_text(data=CHANGELOG, encoding="utf-8")
    (repo / "README.md").write_text(data="# Example\n", encoding="utf-8")
    git(repo, "init", "-q")
    published(repo=repo)
    return repo


def test_the_commit_of_a_release_can_be_tagged(repository: Path) -> None:
    done: subprocess.CompletedProcess[str] = release_check(
        repository, f"VERSION={RELEASED}"
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == ACCEPTED.format(version=RELEASED)
    assert done.stderr == ""


@pytest.mark.parametrize(
    argnames="staged", argvalues=[False, True], ids=["in the folder", "staged"]
)
def test_a_release_that_is_not_committed_is_refused(
    repository: Path, staged: bool
) -> None:
    """The target reads the folder. It said that HEAD could be tagged with the version of a release
    written and not committed: the tag would have named the commit of the version before."""
    write_release(repo=repository, version=NEXT)
    if staged:
        git(repository, "add", "--all")
    refused: subprocess.CompletedProcess[str] = release_check(
        repository, f"VERSION={NEXT}"
    )
    assert refused.returncode != 0
    assert refused.stdout == ""
    assert refused.stderr.splitlines()[0] == NOT_COMMITTED
    # committed and on main, the same two files are what the tag names
    published(repo=repository)
    done: subprocess.CompletedProcess[str] = release_check(
        repository, f"VERSION={NEXT}"
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == ACCEPTED.format(version=NEXT)


@pytest.mark.parametrize(argnames="name", argvalues=["pyproject.toml", "CHANGELOG.md"])
def test_each_file_the_target_reads_has_to_be_committed(
    repository: Path, name: str
) -> None:
    read: Path = repository / name
    read.write_text(data=read.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    refused: subprocess.CompletedProcess[str] = release_check(
        repository, f"VERSION={RELEASED}"
    )
    assert refused.returncode != 0
    assert refused.stderr.splitlines()[0] == NOT_COMMITTED


def test_another_file_of_the_folder_does_not_stop_a_tag(repository: Path) -> None:
    """A tag names a commit: a file the target does not read, changed or new, says nothing of it."""
    (repository / "README.md").write_text(
        data="# Example\n\nA draft.\n", encoding="utf-8"
    )
    (repository / "notes.txt").write_text(data="to do\n", encoding="utf-8")
    done: subprocess.CompletedProcess[str] = release_check(
        repository, f"VERSION={RELEASED}"
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == ACCEPTED.format(version=RELEASED)


def test_another_version_than_the_one_of_the_project_is_refused(
    repository: Path,
) -> None:
    refused: subprocess.CompletedProcess[str] = release_check(
        repository, f"VERSION={NEXT}"
    )
    assert refused.returncode != 0
    assert refused.stdout == ""
    assert refused.stderr.splitlines()[0] == (
        f"✗ pyproject.toml is not at version {NEXT}"
    )


def test_a_version_without_notes_is_refused(repository: Path) -> None:
    (repository / "pyproject.toml").write_text(
        data=PROJECT.format(version=NEXT), encoding="utf-8"
    )
    published(repo=repository)
    refused: subprocess.CompletedProcess[str] = release_check(
        repository, f"VERSION={NEXT}"
    )
    assert refused.returncode != 0
    assert refused.stdout == ""
    assert NEXT in refused.stderr.splitlines()[0]
    assert refused.stderr.startswith("error: ")


def test_a_commit_that_main_does_not_have_is_refused(repository: Path) -> None:
    git(repository, "commit", "-q", "--allow-empty", "-m", "chore: after main")
    refused: subprocess.CompletedProcess[str] = release_check(
        repository, f"VERSION={RELEASED}"
    )
    assert refused.returncode != 0
    assert refused.stdout == ""
    assert refused.stderr.splitlines()[0] == (
        "✗ HEAD is not a commit of origin/main: a release is tagged on main"
    )


def test_the_version_to_check_has_to_be_given(repository: Path) -> None:
    refused: subprocess.CompletedProcess[str] = release_check(repository)
    assert refused.returncode != 0
    assert refused.stdout == ""
    assert refused.stderr.splitlines()[0] == ("usage: make release-check VERSION=X.Y.Z")
