"""The command line of HustleOps.

    hustleops --version    print the version of the package
    hustleops --help       print what the command line can do

A command arrives with the feature it runs: collecting the postings, reading them,
scoring them, sending them. Until the first one, the command line prints its help.
"""

from __future__ import annotations

import argparse

from hustleops import __version__

DESCRIPTION = "AI agents that run the job hunt like production ops."


def parser() -> argparse.ArgumentParser:
    """The options of the command line."""
    options = argparse.ArgumentParser(prog="hustleops", description=DESCRIPTION)
    options.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    return options


def main(argv: list[str] | None = None) -> int:
    """Run the command line with these arguments, or with those of the process.

    Returns the exit code. `--version` and `--help` print and leave by themselves,
    as argparse writes them: with SystemExit.
    """
    options: argparse.ArgumentParser = parser()
    options.parse_args(args=argv)
    options.print_help()
    return 0
