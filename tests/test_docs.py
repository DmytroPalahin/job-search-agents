"""Links of the Markdown files of the repository.

A relative link must open a file of the repository, and a link to a heading must find
it: a renamed file or section breaks no link unnoticed. A link to this repository on
GitHub (`.../blob/main/<path>`) must name a file that exists.

The *Links* workflow requests every address with lychee, on a pull request that changes
a Markdown file; this test needs no network and runs with every commit.
"""

from __future__ import annotations

import re
import tomllib
from typing import TYPE_CHECKING
from urllib.parse import SplitResult, unquote, urlsplit

from markdown_it import MarkdownIt
import pytest

from tools import REPO_URL, ROOT
from tools.slug import Slugger

if TYPE_CHECKING:
    from pathlib import Path

    from markdown_it.token import Token

DOCS: list[Path] = sorted(
    [
        *ROOT.glob(pattern="*.md"),
        *ROOT.glob(pattern="docs/**/*.md"),
        *ROOT.glob(pattern=".github/*.md"),
    ]
)
# the path of this repository in an address of GitHub: /<owner>/<name>/
REPOSITORY: str = urlsplit(url=REPO_URL).path + "/"
HTML_LINK: re.Pattern[str] = re.compile(
    pattern=r"(?:href|src|srcset)=\"(?P<link>[^\"]+)\""
)
PARSER: MarkdownIt = MarkdownIt("commonmark").enable("table")


def tokens_of(path: Path) -> list[Token]:
    return PARSER.parse(src=path.read_text(encoding="utf-8"), env={})


def anchors(path: Path) -> set[str]:
    """Anchors GitHub gives the headings of a file; a repeated one gets -1, -2..."""
    slugger = Slugger()
    tokens: list[Token] = tokens_of(path=path)
    found: set[str] = set()
    for index, token in enumerate(tokens):
        if token.type == "heading_open":
            text: str = "".join(
                child.content
                for child in tokens[index + 1].children or []
                if child.type in {"text", "code_inline"}
            )
            found.add(slugger.slug(text=text))
    return found


def headings(path: Path) -> list[str]:
    """The text of each heading of a file, as it is written."""
    tokens: list[Token] = tokens_of(path=path)
    return [
        tokens[index + 1].content
        for index, token in enumerate(tokens)
        if token.type == "heading_open"
    ]


def links(path: Path) -> list[str]:
    """Targets of the links and images of a file, HTML ones too, outside code blocks."""
    found: list[str] = []
    for token in tokens_of(path=path):
        if token.type in {"html_block", "html_inline"}:
            found.extend(HTML_LINK.findall(string=token.content))
        for child in token.children or []:
            if child.type == "link_open":
                found.append(str(child.attrGet(name="href")))
            elif child.type == "image":
                found.append(str(child.attrGet(name="src")))
            elif child.type == "html_inline":
                found.extend(HTML_LINK.findall(string=child.content))
    return found


def target(link: str, source: Path) -> tuple[Path, str] | None:
    """File of the repository a link opens, with its anchor; None for another site."""
    parts: SplitResult = urlsplit(url=link)
    if parts.scheme in {"http", "https"}:
        path: str = unquote(string=parts.path)
        if parts.netloc != "github.com" or not path.startswith(REPOSITORY):
            return None
        path = path.removeprefix(REPOSITORY)
        for prefix in ("blob/main/", "tree/main/", "raw/main/"):
            if path.startswith(prefix):
                return ROOT / path.removeprefix(prefix), parts.fragment
        return None
    if parts.scheme:  # mailto:, data:
        return None
    file: Path = source.parent / unquote(string=parts.path) if parts.path else source
    return file, unquote(string=parts.fragment)


def test_the_documents_are_found() -> None:
    names: set[str] = {doc.relative_to(ROOT).as_posix() for doc in DOCS}
    assert {"README.md", "CHANGELOG.md", "CONTRIBUTING.md", "SECURITY.md"} <= names
    assert {"CODE_OF_CONDUCT.md", "docs/ARCHITECTURE.md", "docs/adr/README.md"} <= names
    assert ".github/PULL_REQUEST_TEMPLATE.md" in names


def test_an_anchor_is_the_one_github_writes(tmp_path: Path) -> None:
    page: Path = tmp_path / "page.md"
    page.write_text(
        data="# 🚀 CI/CD\n\n## Editor `settings`\n\n## Notes\n\n## Notes\n",
        encoding="utf-8",
    )
    assert anchors(path=page) == {"-cicd", "editor-settings", "notes", "notes-1"}


def test_a_link_inside_a_code_block_is_not_a_link(tmp_path: Path) -> None:
    page: Path = tmp_path / "page.md"
    page.write_text(
        data='[a](one.md) <a href="two.md">b</a>\n\n```text\n[c](three.md)\n```\n',
        encoding="utf-8",
    )
    assert links(path=page) == ["one.md", "two.md"]


def test_every_image_of_a_picture_is_a_link(tmp_path: Path) -> None:
    """A reader sees one of them: which one depends on the theme and on the screen."""
    page: Path = tmp_path / "page.md"
    page.write_text(
        data='<picture>\n  <source srcset="dark.svg">\n'
        '  <img src="light.svg" alt="a">\n</picture>\n',
        encoding="utf-8",
    )
    assert links(path=page) == ["dark.svg", "light.svg"]


def test_a_link_is_followed_to_its_file(tmp_path: Path) -> None:
    source: Path = tmp_path / "docs" / "page.md"
    assert target(link="../README.md#-setup", source=source) == (
        tmp_path / "docs" / ".." / "README.md",
        "-setup",
    )
    assert target(link="#notes", source=source) == (source, "notes")
    assert target(link=f"{REPO_URL}/blob/main/Makefile", source=source) == (
        ROOT / "Makefile",
        "",
    )
    assert target(link=f"{REPO_URL}/tree/main/tests#top", source=source) == (
        ROOT / "tests",
        "top",
    )


@pytest.mark.parametrize(
    argnames="link",
    argvalues=[
        "https://example.com/page.md",
        "https://github.com/DmytroPalahin/git-cheat-sheet/blob/main/Makefile",
        f"{REPO_URL}/issues",
        f"{REPO_URL}/security/advisories/new",
        "mailto:someone@example.com",
    ],
)
def test_a_link_to_another_place_is_left_to_lychee(link: str, tmp_path: Path) -> None:
    assert target(link=link, source=tmp_path / "page.md") is None


@pytest.mark.parametrize(
    argnames="doc", argvalues=DOCS, ids=lambda doc: doc.relative_to(ROOT).as_posix()
)
def test_links_to_the_repository_open(doc: Path) -> None:
    broken: list[str] = []
    for link in links(path=doc):
        found: tuple[Path, str] | None = target(link=link, source=doc)
        if found is None:
            continue
        file, fragment = found
        if not file.exists():
            broken.append(f"{link}: no such file in the repository")
        elif fragment and file.suffix == ".md" and fragment not in anchors(path=file):
            broken.append(f"{link}: no heading of {file.name} has this anchor")
    assert not broken, "\n".join(broken)


@pytest.mark.parametrize(
    argnames="doc", argvalues=DOCS, ids=lambda doc: doc.relative_to(ROOT).as_posix()
)
def test_a_heading_has_no_invisible_character(doc: Path) -> None:
    """U+FE0F, after an emoji such as a gear, goes into the anchor and breaks links."""
    marked: list[str] = [
        heading
        for heading in headings(path=doc)
        if "\N{VARIATION SELECTOR-16}" in heading
    ]
    assert not marked, f"an emoji of {marked} needs U+FE0F: take another one"


@pytest.mark.parametrize(
    argnames="name", argvalues=["CONTRIBUTING.md", "docs/ARCHITECTURE.md"]
)
def test_the_manuals_name_the_python_of_development(name: str) -> None:
    """A move to another Python is not finished until the documents say so."""
    version: str = (ROOT / ".python-version").read_text(encoding="utf-8").strip()
    assert f"Python {version}" in (ROOT / name).read_text(encoding="utf-8")


def test_the_readme_names_the_oldest_python_the_package_supports() -> None:
    with (ROOT / "pyproject.toml").open(mode="rb") as file:
        oldest: str = tomllib.load(file)["project"]["requires-python"]
    readme: str = (ROOT / "README.md").read_text(encoding="utf-8")
    assert f"[![Python {oldest.removeprefix('>=')}+]" in readme
