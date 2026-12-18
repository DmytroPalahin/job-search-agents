"""The browser that draws the social preview: how it is found, and what it draws.

The tests that draw a page are skipped on a machine without a browser.
"""

import hashlib
from pathlib import Path
import subprocess

import pytest

from tools import chrome
from tools.chrome import capture, find_chrome
from tools.social import png_size

# a square on a white page, in the colour it is given
PAGE = """<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <title>A square</title>
    <style>
      body {{
        margin: 0;
        background: #fff;
      }}

      div {{
        width: 60px;
        height: 60px;
        background: {colour};
      }}
    </style>
  </head>
  <body>
    <div></div>
  </body>
</html>
"""
BEFORE = "#000"
AFTER = "#2a7"
# the same square, on its way from one colour to the other when the page is loaded: the script asks
# for its style first, as a browser that has drawn the page once has it, so the change is a motion.
# A reader who asked for less motion gets the last colour at once
MOVING = """<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <title>A square that changes</title>
    <style>
      body {{
        margin: 0;
        background: #fff;
      }}

      div {{
        width: 60px;
        height: 60px;
        background: {before};
        transition: background-color 3s linear;
      }}

      div.arrived {{
        background: {after};
      }}

      @media (prefers-reduced-motion: reduce) {{
        div {{
          transition: none;
        }}
      }}
    </style>
  </head>
  <body>
    <div></div>
    <script>
      const square = document.querySelector("div");
      void getComputedStyle(square).backgroundColor;
      square.className = "arrived";
    </script>
  </body>
</html>
"""


@pytest.fixture
def no_browser(monkeypatch: pytest.MonkeyPatch) -> None:
    """A machine without the variable and without any of the browsers."""
    monkeypatch.delenv(name="CHROME", raising=False)
    monkeypatch.setattr(target=chrome, name="CANDIDATES", value=("no-such-browser",))


@pytest.fixture
def browser() -> str:
    """The browser of this machine: without one, nothing is drawn."""
    try:
        return find_chrome()
    except SystemExit:
        pytest.skip(reason="no browser on this machine")


def drawn(browser: str, folder: Path, name: str, page: str) -> str:
    """The picture the browser draws of a page: what tells it from another picture."""
    source: Path = folder / f"{name}.html"
    source.write_text(data=page, encoding="utf-8")
    image: Path = folder / f"{name}.png"
    capture(
        chrome=browser,
        address=source.as_uri(),
        image=image,
        width=120,
        height=90,
        scale=2,
    )
    assert png_size(path=image) == (240, 180)
    return hashlib.sha256(image.read_bytes()).hexdigest()


def test_the_variable_names_the_browser(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(name="CHROME", value="/opt/browser")
    assert find_chrome() == "/opt/browser"


@pytest.mark.usefixtures("no_browser")
def test_a_browser_is_found_by_its_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    binary: Path = tmp_path / "Chromium"
    binary.write_text(data="", encoding="utf-8")
    monkeypatch.setattr(
        target=chrome, name="CANDIDATES", value=("no-such-browser", str(object=binary))
    )
    assert find_chrome() == str(object=binary)


@pytest.mark.usefixtures("no_browser")
def test_a_browser_is_found_on_the_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    binary: Path = tmp_path / "no-such-browser"
    binary.write_text(data="#!/bin/sh\n", encoding="utf-8")
    binary.chmod(mode=0o755)
    monkeypatch.setenv(name="PATH", value=str(object=tmp_path))
    assert find_chrome() == str(object=binary)


@pytest.mark.usefixtures("no_browser")
def test_a_machine_without_browser_is_told_what_to_set() -> None:
    with pytest.raises(expected_exception=SystemExit, match="CHROME=/path/to/chrome"):
        find_chrome()


def test_a_page_is_drawn_as_it_is_and_the_same_each_time(
    browser: str, tmp_path: Path
) -> None:
    """A picture is committed: one page has one picture, and another page another."""
    before: str = drawn(
        browser=browser,
        folder=tmp_path,
        name="before",
        page=PAGE.format(colour=BEFORE),
    )
    again: str = drawn(
        browser=browser,
        folder=tmp_path,
        name="again",
        page=PAGE.format(colour=BEFORE),
    )
    after: str = drawn(
        browser=browser,
        folder=tmp_path,
        name="after",
        page=PAGE.format(colour=AFTER),
    )
    assert before == again
    assert before != after


def test_a_picture_is_taken_of_a_page_at_rest(browser: str, tmp_path: Path) -> None:
    """The browser takes its picture when a page is loaded, and this one would only start to change.

    A picture taken half way through a motion is another file from one run to the next. The browser
    asks for less motion, and the page moves nothing then: it is drawn as it ends.
    """
    moving: str = drawn(
        browser=browser,
        folder=tmp_path,
        name="moving",
        page=MOVING.format(before=BEFORE, after=AFTER),
    )
    arrived: str = drawn(
        browser=browser,
        folder=tmp_path,
        name="arrived",
        page=PAGE.format(colour=AFTER),
    )
    assert moving == arrived


def test_the_browser_is_told_to_ask_for_less_motion(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Also where no browser draws: the tests above are skipped there."""
    image: Path = tmp_path / "picture.png"
    asked: list[list[str]] = []

    def run(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        asked.append(args)
        image.write_bytes(data=b"")
        return subprocess.CompletedProcess(
            args=args, returncode=0, stdout="", stderr=""
        )

    monkeypatch.setattr(target=chrome.subprocess, name="run", value=run)
    capture(
        chrome="browser",
        address="about:blank",
        image=image,
        width=120,
        height=90,
        scale=2,
    )
    assert chrome.STILL == "--force-prefers-reduced-motion"
    assert chrome.STILL in asked[0]
