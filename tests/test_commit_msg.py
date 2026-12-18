import os
from pathlib import Path
import shutil
import subprocess

import pytest

from tools.commit_msg import MAX_HEADER, check_range, main, validate


@pytest.mark.parametrize(
    argnames="message",
    argvalues=[
        "✨ feat(cli): add the collect command",
        "fix: read a posting without a location",
        "📝 docs(architecture): describe the connectors",
        "✨💥 feat(cli)!: rename the collect command",
        "♻️ refactor(tools): split the changelog checks",
        "👷 ci(deps): bump actions/checkout from 6 to 7",
        ":sparkles: feat: shortcode emoji",
        "chore(release): 1.0.0\n\nBody text.",
        "Merge branch 'main' into feat/x",
        "Merge pull request #2 from DmytroPalahin/build/python-project",
        "Merge 67c0e36 into 2c1de86",
        "\n\nfix: a subject after empty lines",
        "feat: " + "x" * (MAX_HEADER - len("feat: ")),
        'Revert "feat: something"',
        "fixup! fix: something",
        "fix: subject\n\n# Please enter the commit message\n# ------------------------ >8 ------------------------\ndiff --git a b",
    ],
)
def test_valid_messages(message: str) -> None:
    assert validate(message=message) is None


@pytest.mark.parametrize(
    argnames=("message", "reason"),
    argvalues=[
        ("small fix", "Conventional Commits"),
        ("feature: add something", "Conventional Commits"),
        ("feat:missing space", "Conventional Commits"),
        ("WIP feat: something", "Conventional Commits"),
        ("feat: " + "x" * 120, "characters"),
        ("feat: " + "x" * (MAX_HEADER + 1 - len("feat: ")), "100 at most"),
        ("Привет мир feat: a word is not an emoji", "Conventional Commits"),
        ("Merge the two tables of the postings", "Conventional Commits"),
        ("\n# only a comment\n", "empty"),
        ("feat: subject\nbody right after", "second line"),
        ("", "empty"),
    ],
)
def test_invalid_messages(message: str, reason: str) -> None:
    error: str | None = validate(message=message)
    assert error is not None
    assert reason in error


def test_the_hook_exits_with_0_1_or_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    message: Path = tmp_path / "COMMIT_EDITMSG"
    message.write_text(
        data="🐛 fix(cli): print the version on one line\n", encoding="utf-8"
    )
    assert main(argv=[str(object=message)]) == 0
    assert capsys.readouterr().err == ""
    message.write_text(data="small fix\n", encoding="utf-8")
    assert main(argv=[str(object=message)]) == 1
    assert capsys.readouterr().err.startswith("✗ 'small fix' does not follow")
    assert main(argv=[]) == 2
    assert capsys.readouterr().err.startswith("usage:")


@pytest.fixture
def history(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A repository with three commits: a first one, a valid subject, then a refused one."""
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name=name)  # a hook exports the repository of the commit
    monkeypatch.setenv(name="HOME", value=str(object=tmp_path))
    monkeypatch.setenv(name="GIT_CONFIG_NOSYSTEM", value="1")
    git: str | None = shutil.which(cmd="git")
    assert git
    repo: Path = tmp_path / "repo"
    commit: list[str] = [
        git,
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.com",
    ]
    commit += ["-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty"]
    # git by its full path, with arguments written in this test
    subprocess.run(args=[git, "init", "-q", str(object=repo)], check=True)
    for subject in [
        "🎉 chore: first commit",
        "🐛 fix(cli): a valid subject",
        "small fix",
    ]:
        subprocess.run(
            args=[*commit, "-m", f"{subject}\n\nA body.\n"], cwd=repo, check=True
        )
    return repo


def test_the_commits_of_a_range_are_checked(
    history: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert check_range(revisions="HEAD~2..HEAD~1", cwd=history) == 0
    assert capsys.readouterr().out.startswith("✓ 1 commit message(s)")
    assert check_range(revisions="HEAD~2..HEAD", cwd=history) == 1
    refused: list[str] = capsys.readouterr().err.splitlines()
    assert len(refused) == 3  # one commit, and the three lines of its message
    assert "'small fix' does not follow Conventional Commits" in refused[0]


def test_a_range_that_git_does_not_know_is_an_error_of_usage(
    history: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert check_range(revisions="no-such-branch..HEAD", cwd=history) == 2
    assert capsys.readouterr().err.startswith("error: ")
    assert check_range(revisions="--all", cwd=history) == 2
