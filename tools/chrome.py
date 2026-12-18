"""The browser that draws the social preview: Chrome, Chromium or Edge.

Set $CHROME to use a specific binary.
"""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

CANDIDATES: tuple[str, ...] = (
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
)
# The browser takes a picture as soon as a page is loaded, and a page may still be moving then: a
# transition caught half way gives another file from one run to the next. The browser asks the page
# for less motion, as a reader can, and a page that then moves nothing has no middle of a motion to
# draw. Running the clock of the page ahead (--virtual-time-budget) did it on a Mac, and left a page
# in the middle of its motion on Linux.
STILL: str = "--force-prefers-reduced-motion"


def find_chrome() -> str:
    if from_env := os.environ.get("CHROME"):
        return from_env
    for candidate in CANDIDATES:
        if found := shutil.which(cmd=candidate):
            return found
        if Path(candidate).is_file():
            return candidate
    raise SystemExit(
        "error: Chrome or Chromium is needed to draw the social preview; "
        "set CHROME=/path/to/chrome"
    )


def capture(
    chrome: str, address: str, image: Path, width: int, height: int, scale: int
) -> None:
    """Draw a page into a PNG: width x height CSS pixels, each one on scale x scale pixels of the image.

    The page is asked for less motion (STILL): one that then moves nothing gives one image.
    """
    image.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory(prefix="hustleops-chrome-") as profile:
        command: list[str] = [
            chrome,
            "--headless",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-extensions",
            "--hide-scrollbars",
            f"--user-data-dir={profile}",
            f"--window-size={width},{height}",
            f"--force-device-scale-factor={scale}",
            STILL,
            f"--screenshot={image}",
            address,
        ]
        if os.environ.get("CI"):
            command.insert(1, "--no-sandbox")
        # the browser found by find_chrome, with arguments built here
        result: subprocess.CompletedProcess[str] = subprocess.run(
            args=command, capture_output=True, text=True, timeout=120, check=False
        )
    if result.returncode != 0 or not image.is_file():
        sys.stderr.write(result.stderr[-4000:])
        raise SystemExit(f"error: Chrome drew no {image.name}")
