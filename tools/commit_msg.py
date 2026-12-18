"""Commit messages: Conventional Commits, optionally preceded by one emoji.

    python -m tools.commit_msg <file>                    the commit-msg hook: one message, in a file
    python -m tools.commit_msg --range origin/main..HEAD  the commits a branch adds, as CI checks them

    ✨ feat(cli): add the collect command
    fix: read a posting without a location
    ✨💥 feat(cli)!: rename the collect command

Merge, revert, fixup!, squash! and amend! messages written by Git itself are accepted.
An emoji is made of symbols: a word in another alphabet is not one.
"""

from __future__ import annotations

from pathlib import Path
import re
import shutil
import subprocess
import sys

from tools import ROOT

TYPES = (
    "feat",
    "fix",
    "perf",
    "refactor",
    "docs",
    "test",
    "style",
    "ci",
    "build",
    "chore",
    "revert",
)
HEADER: re.Pattern[str] = re.compile(
    pattern=r"^(?:(?:(?:(?!\w)[^\x00-\x7F])+|:[a-z0-9_+-]+:) )*"
    rf"(?P<type>{'|'.join(TYPES)})"
    r"(?:\((?P<scope>[\w./-]+)\))?(?P<breaking>!)?: (?P<subject>\S.*)$"
)
GENERATED: re.Pattern[str] = re.compile(
    pattern=r"^(?:Merge (?:branch|branches|commit|pull request|remote-tracking branch|tag) "
    r"|Merge [0-9a-f]{7,40} into |Revert \"|(?:fixup|squash|amend)! )"
)
MAX_HEADER = 100


def validate(message: str) -> str | None:
    """Return an error message, or None if the commit message is valid."""
    lines: list[str] = [
        line for line in message.splitlines() if not line.startswith("#")
    ]
    while (
        lines and not lines[0].strip()
    ):  # git drops the empty lines before the subject
        del lines[0]
    header: str = lines[0].strip() if lines else ""
    if not header:
        return "the commit message is empty"
    if GENERATED.match(string=header):
        return None
    if len(header) > MAX_HEADER:
        return f"the first line has {len(header)} characters; {MAX_HEADER} at most"
    if not HEADER.match(string=header):
        return (
            f"'{header}' does not follow Conventional Commits.\n"
            f"Expected: [emoji ]<type>[(scope)][!]: <subject>, with type in {', '.join(TYPES)}\n"
            "Example:  ✨ feat(cli): add the collect command"
        )
    if len(lines) > 1 and lines[1].strip():
        return "leave the second line empty between the subject and the body"
    return None


def messages_of(revisions: str, cwd: Path) -> list[tuple[str, str]]:
    """(short hash, message) of each commit of a range of revisions, oldest first."""
    git: str | None = shutil.which(cmd="git")
    if git is None:
        raise ValueError("git is not installed")
    # git by its full path; "--end-of-options": a range is never read as an option
    result: subprocess.CompletedProcess[str] = subprocess.run(
        args=[
            git,
            "log",
            "-z",
            "--reverse",
            "--format=%h%n%B",
            "--end-of-options",
            revisions,
        ],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise ValueError(result.stderr.strip() or f"git log {revisions} failed")
    commits: list[tuple[str, str]] = []
    for entry in filter(None, result.stdout.split(sep="\0")):
        commit, _, message = entry.partition("\n")
        commits.append((commit, message))
    return commits


def check_range(revisions: str, cwd: Path = ROOT) -> int:
    try:
        commits: list[tuple[str, str]] = messages_of(revisions=revisions, cwd=cwd)
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    refused: list[str] = [
        f"✗ {commit}: {error}"
        for commit, message in commits
        if (error := validate(message=message))
    ]
    if refused:
        print("\n".join(refused), file=sys.stderr)
        return 1
    print(f"✓ {len(commits)} commit message(s) of {revisions} follow the convention")
    return 0


def main(argv: list[str] | None = None) -> int:
    args: list[str] = sys.argv[1:] if argv is None else argv
    match args:
        case ["--range", revisions]:
            return check_range(revisions=revisions)
        case [path] if not path.startswith("-"):
            error: str | None = validate(message=Path(path).read_text(encoding="utf-8"))
            if error:
                print(f"✗ {error}", file=sys.stderr)
                return 1
            return 0
        case _:
            print(
                "usage: python -m tools.commit_msg <commit-message-file>\n"
                "       python -m tools.commit_msg --range <revisions>",
                file=sys.stderr,
            )
            return 2


if __name__ == "__main__":
    raise SystemExit(main())
