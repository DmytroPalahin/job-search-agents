"""Read and check CHANGELOG.md (Keep a Changelog format).

python -m tools.changelog check           validate the structure
python -m tools.changelog notes v1.2.0    print the notes of a release (used by the Release workflow)
"""

from __future__ import annotations

import datetime as dt
from itertools import pairwise
from pathlib import Path
import re
import sys

from tools import ROOT

CHANGELOG: Path = ROOT / "CHANGELOG.md"
SECTION: re.Pattern[str] = re.compile(
    pattern=r"^## \[(?P<version>[^\]]+)\](?: - (?P<date>\d{4}-\d{2}-\d{2}))?\s*$",
    flags=re.MULTILINE,
)
HEADING: re.Pattern[str] = re.compile(pattern=r"^## .*$", flags=re.MULTILINE)
ENTRY: re.Pattern[str] = re.compile(pattern=r"^- \S", flags=re.MULTILINE)
LINK: re.Pattern[str] = re.compile(
    pattern=r"^\[(?P<version>[^\]]+)\]: (?P<url>\S+)\s*$", flags=re.MULTILINE
)
SEMVER: re.Pattern[str] = re.compile(pattern=r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$")
CATEGORIES = {"Added", "Changed", "Deprecated", "Removed", "Fixed", "Security"}


def sections(text: str) -> list[tuple[str, str | None, str]]:
    """(version, date, body) for every "## [version] - date" section, in file order."""
    matches: list[re.Match[str]] = list(SECTION.finditer(string=text))
    out: list[tuple[str, str | None, str]] = []
    for index, match in enumerate(matches):
        end: int = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        body: str = text[match.end() : end]
        if links := LINK.search(string=body):
            body = body[: links.start()]
        out.append((match["version"], match["date"], body.strip()))
    return out


def notes(text: str, version: str) -> str:
    version = version.removeprefix("v")
    for name, _date, body in sections(text=text):
        if name == version:
            if not body:
                raise ValueError(f"the section of {version} is empty")
            return body + "\n"
    raise ValueError(
        f"no section for {version} in CHANGELOG.md; add '## [{version}] - YYYY-MM-DD' first"
    )


def _semver_key(version: str) -> tuple[int, ...]:
    return tuple(
        int(part) for part in version.split(sep="-", maxsplit=1)[0].split(sep=".")
    )


def expected_link_suffixes(versions: list[str]) -> dict[str, str]:
    """What each link reference must end with: a comparison with the previous release's tag."""
    if not versions:
        return {}
    expected = {"Unreleased": f"/compare/v{versions[0]}...HEAD"}
    for newer, older in pairwise(versions):
        expected[newer] = f"/compare/v{older}...v{newer}"
    expected[versions[-1]] = f"/releases/tag/v{versions[-1]}"
    return expected


def is_a_date(text: str) -> bool:
    try:
        dt.date.fromisoformat(text)
    except ValueError:
        return False
    return True


def problems(text: str) -> list[str]:
    found: list[tuple[str, str | None, str]] = sections(text=text)
    # a heading that misses the format would be read as text of the section above it
    issues: list[str] = [
        f"'{heading.strip()}' is not the heading of a section: ## [X.Y.Z] - YYYY-MM-DD"
        for heading in HEADING.findall(string=text)
        if not SECTION.match(string=heading)
    ]
    if not found or found[0][0] != "Unreleased":
        issues.append("the first section must be '## [Unreleased]'")
    releases: list[tuple[str, str | None, str]] = [
        section for section in found if section[0] != "Unreleased"
    ]
    for version, date, body in releases:
        if not SEMVER.match(string=version):
            issues.append(f"[{version}] is not a semantic version")
        if date is None:
            issues.append(f"[{version}] has no date (## [{version}] - YYYY-MM-DD)")
        elif not is_a_date(text=date):
            issues.append(f"[{version}] has a date that does not exist: {date}")
        if not ENTRY.search(string=body):
            issues.append(f"[{version}] has no entry: a release lists what it changes")
    versions: list[str] = [
        version for version, _, _ in releases if SEMVER.match(string=version)
    ]
    if versions != sorted(versions, key=_semver_key, reverse=True):
        issues.append("releases must be listed from the newest to the oldest")
    links: dict[str, str] = {
        match["version"]: match["url"] for match in LINK.finditer(string=text)
    }
    expected: dict[str, str] = expected_link_suffixes(versions=versions)
    for version, _date, body in found:
        if version not in links:
            issues.append(
                f"[{version}] has no link reference at the bottom of the file"
            )
        elif version in expected and not links[version].endswith(expected[version]):
            issues.append(f"[{version}] link should end with {expected[version]}")
        issues.extend(
            f"[{version}] unknown category '### {heading}'; use one of {sorted(CATEGORIES)}"
            for heading in re.findall(
                pattern=r"^### (.+)$", string=body, flags=re.MULTILINE
            )
            if heading.strip() not in CATEGORIES
        )
    return issues


def main(argv: list[str] | None = None) -> int:
    args: list[str] = sys.argv[1:] if argv is None else argv
    text: str = Path(CHANGELOG).read_text(encoding="utf-8")
    match args:
        case ["check", *_]:
            if issues := problems(text=text):
                print(
                    "\n".join(f"✗ CHANGELOG.md: {issue}" for issue in issues),
                    file=sys.stderr,
                )
                return 1
            print("✓ CHANGELOG.md follows Keep a Changelog")
            return 0
        case ["notes", version]:
            try:
                sys.stdout.write(notes(text=text, version=version))
            except ValueError as error:
                print(f"error: {error}", file=sys.stderr)
                return 1
            return 0
        case _:
            print(__doc__, file=sys.stderr)
            return 2


if __name__ == "__main__":
    raise SystemExit(main())
