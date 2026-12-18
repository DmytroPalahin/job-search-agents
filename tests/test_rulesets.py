"""The rulesets of .github/rulesets/ and the workflow they rely on agree.

GitHub holds a copy of each ruleset; the files are the reference. A required check
that no job reports any more would leave every pull request waiting for ever, and a
tag that can be moved names nothing.
"""

import json
from pathlib import Path
import re
from typing import Any

import pytest

from tools import ROOT

RULESETS: Path = ROOT / ".github" / "rulesets"
WORKFLOW: Path = ROOT / ".github" / "workflows" / "ci.yml"
RELEASE: Path = ROOT / ".github" / "workflows" / "release.yml"
# the app of GitHub Actions: a status of the same name sent by another tool does not
# count
GITHUB_ACTIONS = 15368


def ruleset(name: str) -> dict[str, Any]:
    return json.loads(s=(RULESETS / name).read_text(encoding="utf-8"))


def rules_of(name: str) -> dict[str, dict[str, Any]]:
    """Parameters of each rule of a ruleset, by rule type."""
    return {
        rule["type"]: rule.get("parameters", {}) for rule in ruleset(name=name)["rules"]
    }


def job_names() -> set[str]:
    """The `name` of each job of the workflow, as GitHub shows it on a pull request."""
    names: list[str] = re.findall(
        pattern=r"^    name: (.+?)(?: +#.*)?$",
        string=WORKFLOW.read_text(encoding="utf-8"),
        flags=re.MULTILINE,
    )
    return {name.strip("\"'") for name in names}


def pull_request_trigger() -> str:
    """The lines of the `pull_request:` trigger of the workflow."""
    found: re.Match[str] | None = re.search(
        pattern=r"^  pull_request:.*\n((?:    .*\n)*)",
        string=WORKFLOW.read_text(encoding="utf-8"),
        flags=re.MULTILINE,
    )
    assert found, "ci.yml has no pull_request trigger"
    return found.group(0)


def test_every_ruleset_of_the_folder_is_known() -> None:
    """A ruleset added to the folder has no test until its name is written here."""
    assert sorted(path.name for path in RULESETS.glob(pattern="*.json")) == [
        "main.json",
        "release-tags.json",
    ]


def test_the_ruleset_applies_to_the_default_branch() -> None:
    main: dict[str, Any] = ruleset(name="main.json")
    assert main["target"] == "branch"
    assert main["conditions"]["ref_name"] == {
        "include": ["~DEFAULT_BRANCH"],
        "exclude": [],
    }


def test_required_checks_are_jobs_of_the_workflow() -> None:
    rule: dict[str, Any] = rules_of(name="main.json")["required_status_checks"]
    checks: list[dict[str, Any]] = rule["required_status_checks"]
    required: set[str] = {check["context"] for check in checks}
    jobs: set[str] = job_names()
    assert required, "main.json requires no check"
    assert required <= jobs, f"no job of ci.yml is named {sorted(required - jobs)}"
    assert all(check["integration_id"] == GITHUB_ACTIONS for check in checks)


def test_the_workflow_runs_on_every_pull_request() -> None:
    trigger: str = pull_request_trigger()
    assert "paths" not in trigger, "a path filter leaves the required check waiting"
    assert "branches" not in trigger or "main" in trigger


@pytest.mark.parametrize(argnames="name", argvalues=["main.json", "release-tags.json"])
def test_a_ruleset_is_enforced(name: str) -> None:
    """A ruleset "disabled" or in "evaluate" mode keeps its rules and applies none."""
    assert ruleset(name=name)["enforcement"] == "active"


def test_the_branch_is_up_to_date_before_the_merge() -> None:
    rule: dict[str, Any] = rules_of(name="main.json")["required_status_checks"]
    assert rule["strict_required_status_checks_policy"] is True


def test_main_changes_through_signed_pull_requests_only() -> None:
    rules: dict[str, dict[str, Any]] = rules_of(name="main.json")
    assert {"pull_request", "required_signatures"} <= set(rules)
    assert {"deletion", "non_fast_forward"} <= set(rules)
    # GitHub cannot sign the commits it rewrites
    assert "rebase" not in rules["pull_request"]["allowed_merge_methods"]


def test_the_owner_is_bound_by_the_rules_of_main() -> None:
    actors: list[dict[str, Any]] = ruleset(name="main.json")["bypass_actors"]
    assert all(actor["bypass_mode"] == "pull_request" for actor in actors)


def test_a_release_tag_is_never_moved_or_deleted() -> None:
    tags: dict[str, Any] = ruleset(name="release-tags.json")
    assert tags["target"] == "tag"
    assert tags["conditions"]["ref_name"] == {
        "include": ["refs/tags/v*"],
        "exclude": [],
    }
    assert {"deletion", "non_fast_forward", "update"} <= set(
        rules_of(name="release-tags.json")
    )
    # nobody steps over the rule, the owner included
    assert tags["bypass_actors"] == []


def test_a_tag_that_publishes_a_release_is_protected() -> None:
    """release.yml starts on the tags vX.Y.Z: the ruleset holds every tag v*."""
    started: re.Match[str] | None = re.search(
        pattern=r'^    tags: \["(?P<tags>[^"]+)"\]',
        string=RELEASE.read_text(encoding="utf-8"),
        flags=re.MULTILINE,
    )
    assert started, "release.yml starts on no tag"
    assert started["tags"].startswith("v")
    included: list[str] = ruleset(name="release-tags.json")["conditions"]["ref_name"][
        "include"
    ]
    assert included == ["refs/tags/v*"]
