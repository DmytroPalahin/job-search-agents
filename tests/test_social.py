"""The social preview: the images kept in the repository, and the page they are drawn from.

Chrome draws the images, so no test builds them: the tests read what is committed. The page says
what the README says, and nothing but these tests keeps the two alike: its sentence, the steps of the
pipeline, the decisions a posting waits for. They also read its colours, since an image cannot be
asked for more contrast once it is drawn.
"""

import html
from pathlib import Path
import re
import struct

import pytest

from hustleops.cli import DESCRIPTION
from tools import ROOT
from tools.social import (
    HEIGHT,
    MAX_BYTES,
    PNG_SIGNATURE,
    SCALE,
    SOURCE,
    THEMES,
    WIDTH,
    address_of,
    image_of,
    png_size,
    problems,
)

README: Path = ROOT / "README.md"
# the block of the style sheet that holds the colours of a theme
PALETTES: dict[str, str] = {"dark": ":root", "light": ":root:target"}
# a custom property of a style sheet: its name, and its value up to the semicolon
PROPERTY: re.Pattern[str] = re.compile(pattern=r"(--[\w-]+):\s*([^;]+);")
HEX: re.Pattern[str] = re.compile(pattern=r"#[0-9a-f]{6}")
# a colour written in a rule, and not taken from a property
COLOUR: re.Pattern[str] = re.compile(pattern=r"#[0-9a-fA-F]{3,8}\b|\brgba?\(|\bhsla?\(")
# what WCAG asks of a text, and of a shape that carries a meaning
TEXT = 4.5
SHAPE = 3.0


def page() -> str:
    return SOURCE.read_text(encoding="utf-8")


def style() -> str:
    """The style sheet of the page."""
    found: re.Match[str] | None = re.search(
        pattern=r"<style>(.*?)</style>", string=page(), flags=re.DOTALL
    )
    assert found, "the page has no style sheet"
    return found[1]


def block(selector: str) -> str:
    """The lines of a rule of the style sheet, between its braces."""
    found: re.Match[str] | None = re.search(
        pattern=rf"(?ms)^ *{re.escape(pattern=selector)} \{{$(.*?)^ *\}}$",
        string=style(),
    )
    assert found, f"the style sheet has no block {selector}"
    return found[1]


def palette(theme: str) -> dict[str, str]:
    """The colours of a theme, by the name of their property."""
    return dict(PROPERTY.findall(string=block(selector=PALETTES[theme])))


def text_of(markup: str) -> str:
    """What a reader sees of a piece of the page: its text, without the tags."""
    return html.unescape(s=re.sub(pattern=r"<[^>]+>", repl="", string=markup)).strip()


def element(tag: str, name: str | None = None) -> str:
    """The text of an element of the page, found by its tag and its class."""
    named: str = f' class="{name}"' if name else ""
    found: re.Match[str] | None = re.search(
        pattern=rf"<{tag}{named}>(.*?)</{tag}>", string=page(), flags=re.DOTALL
    )
    assert found, f"the page has no <{tag}{named}>"
    return text_of(markup=found[1])


def items(name: str) -> list[str]:
    """The text of each item of a list of the page, found by its class."""
    found: re.Match[str] | None = re.search(
        pattern=rf'<(?:ul|ol) class="{name}">(.*?)</(?:ul|ol)>',
        string=page(),
        flags=re.DOTALL,
    )
    assert found, f"the page has no list {name}"
    return [
        text_of(markup=item)
        for item in re.findall(
            pattern=r"<li[^>]*>(.*?)</li>", string=found[1], flags=re.DOTALL
        )
    ]


def luminance(colour: str) -> float:
    """The relative luminance of a colour written #rrggbb, as WCAG defines it."""
    channels: list[float] = []
    for start in (1, 3, 5):
        share: float = int(colour[start : start + 2], base=16) / 255
        channels.append(
            share / 12.92 if share <= 0.04045 else ((share + 0.055) / 1.055) ** 2.4
        )
    red, green, blue = channels
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(one: str, other: str) -> float:
    """The contrast ratio of two colours, from 1 (the same) to 21 (black on white)."""
    lighter, darker = sorted(
        (luminance(colour=one), luminance(colour=other)), reverse=True
    )
    return (lighter + 0.05) / (darker + 0.05)


def fake_png(path: Path, width: int, height: int, padding: int = 0) -> Path:
    """A file with the header of a PNG of that size: enough for png_size and problems."""
    header: bytes = PNG_SIGNATURE + struct.pack(">I4sII", 13, b"IHDR", width, height)
    path.write_bytes(header + bytes(padding))
    return path


@pytest.mark.parametrize(argnames="theme", argvalues=THEMES)
def test_the_committed_image_fits_github(theme: str) -> None:
    image: Path = image_of(theme=theme)
    assert image.is_file(), f"{image.name} is missing: run `make social`"
    assert problems(image=image) == []


def test_png_size_reads_the_header(tmp_path: Path) -> None:
    image: Path = fake_png(path=tmp_path / "image.png", width=2560, height=1280)
    assert png_size(path=image) == (2560, 1280)


def test_png_size_refuses_another_file(tmp_path: Path) -> None:
    other: Path = tmp_path / "image.png"
    other.write_text(data="<svg/>", encoding="utf-8")
    with pytest.raises(expected_exception=ValueError, match="not a PNG"):
        png_size(path=other)


def test_an_image_of_another_size_is_a_problem(tmp_path: Path) -> None:
    image: Path = fake_png(path=tmp_path / "small.png", width=WIDTH, height=HEIGHT)
    found: list[str] = problems(image=image)
    assert len(found) == 1
    assert f"not {WIDTH * SCALE} x {HEIGHT * SCALE}" in found[0]


def test_an_image_github_refuses_is_a_problem(tmp_path: Path) -> None:
    image: Path = fake_png(
        path=tmp_path / "heavy.png",
        width=WIDTH * SCALE,
        height=HEIGHT * SCALE,
        padding=MAX_BYTES,
    )
    found: list[str] = problems(image=image)
    assert len(found) == 1
    assert f"the limit is {MAX_BYTES}" in found[0]


def test_the_light_theme_is_the_page_with_a_fragment() -> None:
    assert address_of(theme="dark").endswith("/social-preview.html")
    assert address_of(theme="light").endswith("/social-preview.html#light")
    assert '<html lang="en" id="light">' in page()
    assert sorted(PALETTES) == sorted(THEMES)


def test_the_page_is_as_large_as_the_image_it_gives() -> None:
    body: str = block(selector="body")
    assert f"width: {WIDTH}px;" in body
    assert f"height: {HEIGHT}px;" in body


def test_the_name_and_the_sentence_are_those_of_the_project() -> None:
    """One sentence says what the project is: on the page, in the README, on the command line."""
    readme: str = README.read_text(encoding="utf-8")
    name: str = element(tag="h1")
    sentence: str = element(tag="p", name="sentence")
    assert re.search(
        pattern=rf"^# \S+ {re.escape(pattern=name)}$", string=readme, flags=re.MULTILINE
    ), f"README.md is not titled {name}"
    assert f"\n**{sentence}**\n" in readme
    assert sentence == DESCRIPTION


def test_the_steps_of_the_page_are_those_of_the_readme() -> None:
    """The README numbers the steps a posting goes through: `1. **Collect.** ...`."""
    steps: list[str] = re.findall(
        pattern=r"^\d+\. \*\*(\w+)\.\*\*",
        string=README.read_text(encoding="utf-8"),
        flags=re.MULTILINE,
    )
    assert steps, "README.md numbers no step"
    assert items(name="pipeline") == [step.lower() for step in steps]


def test_the_decisions_of_the_page_are_those_of_the_readme() -> None:
    """A posting is delivered with three buttons, and the README names them."""
    readme: str = " ".join(README.read_text(encoding="utf-8").split())
    named: re.Match[str] | None = re.search(
        pattern=r"three buttons: ([a-z, ]+)\.", string=readme
    )
    assert named, "README.md does not name the three buttons of a posting"
    assert items(name="decisions") == named[1].split(sep=", ")


def test_the_two_themes_name_the_same_colours() -> None:
    dark: dict[str, str] = palette(theme="dark")
    light: dict[str, str] = palette(theme="light")
    assert dark, "the page has no palette"
    assert list(dark) == list(light)
    for colour in (*dark.values(), *light.values()):
        assert HEX.fullmatch(string=colour), f"{colour} is not written #rrggbb"


def test_a_colour_is_written_in_a_palette_and_nowhere_else() -> None:
    """A rule that writes its own colour keeps it in both themes."""
    rules: str = style()
    for selector in PALETTES.values():
        rules = rules.replace(block(selector=selector), "")
    assert COLOUR.findall(string=rules) == []


@pytest.mark.parametrize(argnames="theme", argvalues=THEMES)
def test_a_text_is_read_on_what_it_is_written_on(theme: str) -> None:
    colours: dict[str, str] = palette(theme=theme)
    for surface in ("--page", "--surface"):
        for text in ("--text", "--muted"):
            ratio: float = contrast(one=colours[text], other=colours[surface])
            assert ratio >= TEXT, f"{theme}: {text} on {surface} is {ratio:.2f}:1"
        # the name of the project, the lights, the bar of the score
        mark: float = contrast(one=colours["--accent"], other=colours[surface])
        assert mark >= SHAPE, f"{theme}: --accent on {surface} is {mark:.2f}:1"
    button: float = contrast(one=colours["--on-accent"], other=colours["--accent"])
    assert button >= TEXT, f"{theme}: --on-accent on --accent is {button:.2f}:1"


def test_the_contrast_of_two_colours_is_the_one_of_wcag() -> None:
    assert contrast(one="#000000", other="#ffffff") == pytest.approx(expected=21.0)
    assert contrast(one="#777777", other="#777777") == pytest.approx(expected=1.0)
    # the grey WCAG gives as the lightest that still passes on white
    assert contrast(one="#767676", other="#ffffff") == pytest.approx(
        expected=4.54, abs=0.01
    )


def test_the_page_loads_nothing_and_moves_nothing() -> None:
    """One page gives one image, on any machine and without a network."""
    source: str = page()
    for loaded in (
        "http://",
        "https://",
        "url(",
        "@import",
        "<script",
        "<link",
        "<img",
    ):
        assert loaded not in source, f"the page has `{loaded}`"
    for motion in ("transition", "animation", "@keyframes"):
        assert motion not in style(), f"the style sheet has `{motion}`"
