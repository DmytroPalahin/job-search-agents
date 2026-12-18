"""Tooling of the repository: the checks it writes for itself, run with `python -m tools.<name>`.

The package `hustleops` lives in `src/` and is what a release ships. This folder is not
part of it: it holds what a contributor and CI run on the repository.
"""

from pathlib import Path

ROOT: Path = Path(__file__).resolve().parent.parent
REPO_URL = "https://github.com/DmytroPalahin/job-search-agents"
