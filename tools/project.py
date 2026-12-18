"""The project, as pyproject.toml describes it."""

from __future__ import annotations

import tomllib

from tools import ROOT

# what pyproject.toml says until the first release
UNRELEASED = "0.0.0"


def project_version() -> str:
    """The version of the project: the one of its latest release."""
    with (ROOT / "pyproject.toml").open(mode="rb") as file:
        return tomllib.load(file)["project"]["version"]
