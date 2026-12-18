"""The issue forms and the pull request template keep the parts every change has.

An issue says its Problem, a Proposal, and what is Done when it is closed; a pull
request says What changes, its Checks, What no check covers and its Documentation.
A form that loses a part still opens: only a reader would notice.
"""

from pathlib import Path
import re

import pytest

from tools import REPO_URL, ROOT

GITHUB: Path = ROOT / ".github"
FORMS: list[Path] = sorted(
    form
    for form in (GITHUB / "ISSUE_TEMPLATE").glob(pattern="*.yml")
    if form.name != "config.yml"
)
# a field of a form: its kind, its id, its label
FIELD: re.Pattern[str] = re.compile(
    pattern=r"^  - type: (?P<kind>\w+)\n    id: (?P<id>[\w-]+)\n"
    r"    attributes:\n      label: (?P<label>.+)\n",
    flags=re.MULTILINE,
)
# the three parts of an issue, by the id of their field
PARTS: dict[str, str] = {
    "problem": "Problem",
    "proposal": "Proposal",
    "done": "Done when",
}


def fields_of(form: Path) -> dict[str, tuple[str, str]]:
    """The kind and the label of each field of a form, by its id."""
    return {
        field["id"]: (field["kind"], field["label"])
        for field in FIELD.finditer(string=form.read_text(encoding="utf-8"))
    }


def test_the_forms_are_found() -> None:
    assert [form.name for form in FORMS] == [
        "bug.yml",
        "feature.yml",
        "source.yml",
        "tooling.yml",
    ]


@pytest.mark.parametrize(argnames="form", argvalues=FORMS, ids=lambda form: form.name)
def test_an_issue_says_its_problem_a_proposal_and_when_it_is_done(form: Path) -> None:
    fields: dict[str, tuple[str, str]] = fields_of(form=form)
    for name, label in PARTS.items():
        assert fields.get(name) == ("textarea", label), f"{form.name}: {name}"
    # the three parts come in this order, whatever a form asks between them
    order: list[str] = [name for name in fields if name in PARTS]
    assert order == list(PARTS)


@pytest.mark.parametrize(argnames="form", argvalues=FORMS, ids=lambda form: form.name)
def test_the_problem_is_the_only_part_an_issue_must_have(form: Path) -> None:
    """An issue may report a problem only: the proposal comes with the discussion."""
    text: str = form.read_text(encoding="utf-8")
    required: list[str] = re.findall(
        pattern=r"    id: ([\w-]+)\n(?:    .*\n|      .*\n)*?    validations:\n      required: true",
        string=text,
    )
    assert "problem" in required
    assert "proposal" not in required
    assert "done" not in required


def test_an_issue_starts_from_a_form() -> None:
    config: str = (GITHUB / "ISSUE_TEMPLATE" / "config.yml").read_text(encoding="utf-8")
    assert "blank_issues_enabled: false\n" in config
    # a weakness is not reported in public: the link opens a private advisory
    assert f"    url: {REPO_URL}/security/advisories/new\n" in config


def test_a_pull_request_has_its_four_parts() -> None:
    template: str = (GITHUB / "PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")
    assert re.findall(pattern=r"^## (.+)$", string=template, flags=re.MULTILINE) == [
        "What changes",
        "Checks",
        "What no check covers",
        "Documentation",
    ]
    # the issue is closed by the merge
    assert "\nCloses #\n" in template
    assert "- [ ] `make check` passes locally\n" in template
    assert "- [ ] `CHANGELOG.md` has a line under `## [Unreleased]`\n" in template


def test_the_owner_is_asked_to_review_every_path() -> None:
    owners: list[str] = [
        line
        for line in (GITHUB / "CODEOWNERS").read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#")
    ]
    assert owners == ["* @DmytroPalahin"]
