"""The workflows of .github/workflows/ keep promises that no run of CI checks.

An action called by tag runs whatever commit the tag points to that day: every action
is pinned to a commit, with its version in a comment for the reader and for Dependabot.
GitHub refuses a run that calls an action by tag (a setting of the repository); this
test says so before the push.

The same goes for what a workflow may do and for how long, and for the versions of
Python the tests run on.

A release is published by a workflow that only runs on a version tag, and a tag is
never moved: what would stop it, a check that does not run first or a run that GitHub
cancels, and what would let it publish too much, is read here before the tag.
"""

from pathlib import Path
import re
import tomllib
from typing import Any

import pytest

from tools import ROOT

FOLDER: Path = ROOT / ".github" / "workflows"
WORKFLOWS: list[Path] = sorted(FOLDER.glob(pattern="*.yml"))
# a workflow of this repository, called by another: `$/path` is the file of the commit
# that is running, `./path` the file of the workspace, whatever a step wrote there
LOCAL: re.Pattern[str] = re.compile(pattern=r"\s*(?:- )?uses: (?P<form>\$/|\./)")
USES: re.Pattern[str] = re.compile(
    pattern=r"\s*(?:- )?uses: (?P<action>\S+)@(?P<ref>\S+?)(?: # (?P<version>\S+))?"
)
# a job of a workflow: its key, then its lines up to the next job
JOB: re.Pattern[str] = re.compile(
    pattern=r"^  (?P<key>[\w-]+):\n(?P<body>(?:(?:    .*)?\n)+)", flags=re.MULTILINE
)
CI: Path = FOLDER / "ci.yml"
RELEASE: Path = FOLDER / "release.yml"
# the only job whose token can write: it creates a release and attests its files
WRITER: tuple[str, str] = ("release.yml", "release")
WRITES: set[str] = {"contents: write", "id-token: write", "attestations: write"}


def actions_of(workflow: Path) -> list[re.Match[str]]:
    """Each `uses:` line that names another repository: the action, its pin, its comment."""
    lines: list[str] = workflow.read_text(encoding="utf-8").splitlines()
    called: list[str] = [
        line
        for line in lines
        if re.match(pattern=r"\s*(- )?uses: ", string=line)
        and not LOCAL.match(string=line)
    ]
    found: list[re.Match[str]] = [
        match for line in called if (match := USES.fullmatch(string=line))
    ]
    assert len(found) == len(called), f"{workflow.name}: a `uses:` line was not read"
    return found


def jobs_of(workflow: Path) -> dict[str, str]:
    """The lines of each job of a workflow, by the key of the job."""
    text: str = workflow.read_text(encoding="utf-8")
    jobs: str = text.split(sep="\njobs:\n", maxsplit=1)[1]
    return {job["key"]: job["body"] for job in JOB.finditer(string=jobs)}


def project() -> dict[str, Any]:
    """The `[project]` table of pyproject.toml."""
    with (ROOT / "pyproject.toml").open(mode="rb") as file:
        return tomllib.load(file)["project"]


def test_the_workflows_are_found() -> None:
    assert [workflow.name for workflow in WORKFLOWS] == [
        "ci.yml",
        "links.yml",
        "release.yml",
    ]


def test_the_jobs_of_a_workflow_are_read() -> None:
    assert list(jobs_of(workflow=CI)) == ["lint", "test", "build", "ci"]
    assert list(jobs_of(workflow=RELEASE)) == ["checks", "release"]


@pytest.mark.parametrize(
    argnames="workflow", argvalues=WORKFLOWS, ids=lambda workflow: workflow.name
)
def test_every_action_is_pinned_to_a_commit(workflow: Path) -> None:
    called: list[re.Match[str]] = actions_of(workflow=workflow)
    assert called, f"{workflow.name} calls no action"
    for used in called:
        where: str = f"{workflow.name}: {used['action']}"
        assert re.fullmatch(pattern=r"[0-9a-f]{40}", string=used["ref"]), (
            f"{where} is pinned to '{used['ref']}', not to a commit hash"
        )
        assert re.fullmatch(pattern=r"v?\d+(\.\d+)*", string=used["version"] or ""), (
            f"{where} has no version in a comment after its hash"
        )


@pytest.mark.parametrize(
    argnames="workflow", argvalues=WORKFLOWS, ids=lambda workflow: workflow.name
)
def test_a_workflow_gives_its_token_nothing_by_default(workflow: Path) -> None:
    """Each job then asks for what it needs: to read the repository, but for one."""
    text: str = workflow.read_text(encoding="utf-8")
    assert re.search(pattern=r"^permissions: \{\}", string=text, flags=re.MULTILINE)
    for key, body in jobs_of(workflow=workflow).items():
        asked: list[str] = re.findall(
            pattern=r"^    permissions:(?: \{\})?\n((?:      .*\n)*)",
            string=body,
            flags=re.MULTILINE,
        )
        assert len(asked) == 1, f"{workflow.name}: the job `{key}` asks for nothing"
        if (workflow.name, key) == WRITER:
            # to create the release and to attest its files, and nothing more
            granted: set[str] = {
                line.split(sep="#")[0].strip() for line in asked[0].splitlines()
            }
            assert granted == WRITES
        else:
            assert "write" not in asked[0], f"{workflow.name}: the job `{key}` writes"


@pytest.mark.parametrize(
    argnames="workflow", argvalues=WORKFLOWS, ids=lambda workflow: workflow.name
)
def test_a_job_that_hangs_is_stopped(workflow: Path) -> None:
    """Without a limit of its own, a job runs for six hours before GitHub stops it."""
    for key, body in jobs_of(workflow=workflow).items():
        if re.search(pattern=r"^    uses: ", string=body, flags=re.MULTILINE):
            # a job that calls a workflow takes no limit: the jobs it calls have theirs
            continue
        assert re.search(
            pattern=r"^    timeout-minutes: \d+$", string=body, flags=re.MULTILINE
        ), f"{workflow.name}: the job `{key}` has no timeout"


def test_the_commit_messages_of_a_pull_request_are_checked() -> None:
    """The commit-msg hook only runs where a commit is made, when it is installed."""
    lint: str = jobs_of(workflow=CI)["lint"]
    assert "run: make commits" in lint
    assert "fetch-depth: 0" in lint, (
        "a shallow checkout has no origin/main to compare with"
    )


def test_the_tests_run_on_every_python_the_package_supports() -> None:
    """The project names its versions in three places: they say the same."""
    test: str = jobs_of(workflow=CI)["test"]
    matrix: re.Match[str] | None = re.search(
        pattern=r"^        python: \[(?P<versions>.+)\]$",
        string=test,
        flags=re.MULTILINE,
    )
    assert matrix, "the Test job has no matrix of Python versions"
    tested: list[str] = [
        version.strip('"') for version in matrix["versions"].split(sep=", ")
    ]
    classifier = "Programming Language :: Python :: 3."
    named: list[str] = [
        entry.removeprefix("Programming Language :: Python :: ")
        for entry in project()["classifiers"]
        if entry.startswith(classifier)
    ]
    assert tested == named
    assert project()["requires-python"] == f">={tested[0]}"
    development: str = (ROOT / ".python-version").read_text(encoding="utf-8").strip()
    assert development in tested
    # uv builds the environment with the Python of the matrix, not with .python-version
    assert "      UV_PYTHON: ${{ matrix.python }}" in test
    # a failure on one version does not cancel the others
    assert "      fail-fast: false" in test


def test_the_wheel_is_built_and_run_on_a_pull_request() -> None:
    """The tests import src/: only the wheel says what an installed package holds."""
    build: str = jobs_of(workflow=CI)["build"]
    assert "run: make build" in build
    assert "run: uvx --from dist/hustleops-*.whl hustleops --version" in build
    assert build.index("run: make build") < build.index("run: uvx --from dist/")


def test_the_last_job_waits_for_every_other_job() -> None:
    """The ruleset requires this job only: one it does not wait for is not required."""
    jobs: dict[str, str] = jobs_of(workflow=CI)
    needed: re.Match[str] | None = re.search(
        pattern=r"^    needs: \[(.+)\]$", string=jobs["ci"], flags=re.MULTILINE
    )
    assert needed
    assert needed[1].split(sep=", ") == [key for key in jobs if key != "ci"]
    assert "    if: always()" in jobs["ci"]


@pytest.mark.parametrize(
    argnames="workflow", argvalues=WORKFLOWS, ids=lambda workflow: workflow.name
)
def test_a_file_of_the_repository_is_called_from_the_running_commit(
    workflow: Path,
) -> None:
    for line in workflow.read_text(encoding="utf-8").splitlines():
        if local := LOCAL.match(string=line):
            assert local["form"] == "$/", (
                f"{workflow.name}: `{line.strip()}` reads the workspace, write `$/...`"
            )


def test_a_release_is_published_by_a_version_tag_only() -> None:
    """vX.Y.Z and nothing after: `v1.0.0-rc1` or a branch starts no release."""
    started: re.Match[str] | None = re.search(
        pattern=r"^on:\n(?P<events>(?:  .*\n)+)",
        string=RELEASE.read_text(encoding="utf-8"),
        flags=re.MULTILINE,
    )
    assert started
    assert started["events"] == '  push:\n    tags: ["v[0-9]+.[0-9]+.[0-9]+"]\n'


def test_a_release_waits_for_the_checks_of_ci() -> None:
    """A tag is never moved: a release of a commit that fails a check stays."""
    assert re.search(
        pattern=r"^  workflow_call:",
        string=CI.read_text(encoding="utf-8"),
        flags=re.MULTILINE,
    ), "ci.yml cannot be called by another workflow"
    jobs: dict[str, str] = jobs_of(workflow=RELEASE)
    callers: list[str] = [
        key
        for key, body in jobs.items()
        if "    uses: $/.github/workflows/ci.yml\n" in body
    ]
    assert callers == ["checks"], "release.yml does not call ci.yml"
    assert re.search(
        pattern=r"^    needs: checks(?: +#.*)?$",
        string=jobs["release"],
        flags=re.MULTILINE,
    ), "the job that publishes does not wait for the checks"
    # a job is skipped when one it needs failed, unless it says always()
    assert "always()" not in jobs["release"]


def group_of(workflow: Path) -> str:
    """The concurrency group of a workflow, as written: its expressions are not evaluated."""
    found: re.Match[str] | None = re.search(
        pattern=r"^concurrency:\n(?:  #.*\n)*  group: (?P<group>.+?)(?: +#.*)?$",
        string=workflow.read_text(encoding="utf-8"),
        flags=re.MULTILINE,
    )
    assert found, f"{workflow.name} has no concurrency group"
    return found["group"]


def test_the_called_workflow_does_not_take_the_group_of_its_caller() -> None:
    # called by release.yml, ci.yml sees the name of its caller in github.workflow; two
    # equal groups, compared without case, make GitHub cancel the run as a deadlock
    caller: re.Match[str] | None = re.search(
        pattern=r"^name: (?P<name>.+)$",
        string=RELEASE.read_text(encoding="utf-8"),
        flags=re.MULTILINE,
    )
    assert caller, "release.yml has no name"
    as_called: str = group_of(workflow=CI).replace(
        "${{ github.workflow }}", caller["name"]
    )
    assert group_of(workflow=RELEASE).lower() != as_called.lower()


def test_a_release_that_started_is_not_interrupted() -> None:
    assert re.search(
        pattern=r"^  cancel-in-progress: false(?: +#.*)?$",
        string=RELEASE.read_text(encoding="utf-8"),
        flags=re.MULTILINE,
    )


def test_the_job_that_writes_takes_nothing_from_an_earlier_run() -> None:
    """Its token can create a release: no cache, no token left in the checkout."""
    release: str = jobs_of(workflow=RELEASE)["release"]
    assert re.findall(pattern=r"uses: (\S+)@", string=release) == [
        "actions/checkout",
        "astral-sh/setup-uv",
        "actions/attest-build-provenance",
    ]
    assert "persist-credentials: false" in release
    assert "enable-cache: false" in release
    assert "enable-cache: true" not in release


def test_a_tag_is_checked_before_anything_is_built_or_published() -> None:
    """A tag of another version, without notes or outside main stops the run."""
    release: str = jobs_of(workflow=RELEASE)["release"]
    steps: list[str] = [
        'run: make release-check VERSION="${TAG#v}"',
        'run: make notes VERSION="${TAG#v}" > ',
        "run: make build",
        "uses: actions/attest-build-provenance@",
        "gh release create",
    ]
    places: list[int] = [release.index(step) for step in steps]
    assert places == sorted(places)


def test_the_release_is_created_by_gh_for_a_tag_that_exists() -> None:
    release: str = jobs_of(workflow=RELEASE)["release"]
    published: re.Match[str] | None = re.search(
        pattern=r"gh release create \"\$TAG\" dist/\* (?:.*\n)*?.*--verify-tag",
        string=release,
    )
    assert published, "the release is not created by gh, or gh may create its tag"
    assert "--notes-file" in published[0]


def test_every_file_of_a_release_is_attested() -> None:
    """The attestation and the upload name the same files: everything in dist/."""
    release: str = jobs_of(workflow=RELEASE)["release"]
    assert "          subject-path: dist/*\n" in release
    assert 'gh release create "$TAG" dist/* ' in release
