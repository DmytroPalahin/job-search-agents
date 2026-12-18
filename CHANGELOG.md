# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html). Until version 1.0.0 the command line and the
configuration may change in a **minor** version; a **patch** version fixes a bug or the tooling.

## [Unreleased]

### Added

- The Python project, managed with uv: the package `hustleops`, typed, with a command line that prints
  its version (`hustleops --version`, `python -m hustleops`). Ruff, ty, pytest and coverage follow the
  rules of `pyproject.toml`.
- The pre-commit hooks: the files of a commit, its message (Conventional Commits, with an optional
  emoji), and the tests before a push. `make setup` installs them.
- A `Makefile` with one command per task, listed by `make help`: `make check` runs what CI runs.
- This changelog, checked by `make changelog`, and `make release-check`, which says whether a commit can
  be tagged.

[Unreleased]: https://github.com/DmytroPalahin/job-search-agents/commits/main
