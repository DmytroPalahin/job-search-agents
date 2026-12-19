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
- The workflows: **CI** runs the hooks, the tests on Python 3.12, 3.13 and 3.14 and a build of the
  package on every pull request; **Release** publishes a tag `vX.Y.Z` as a GitHub release, with the
  wheel, the source archive and their provenance attestation; **Links** requests every link once a week.
  Dependabot proposes the new versions of the actions, of the Python packages and of the hooks.
- The issue forms (a bug, a feature, a job source, the tooling), each with its **Problem**, a
  **Proposal** and what is **Done when** it is closed, and the pull request template.
- The rules of the repository as files: `main` changes only through a pull request with signed commits
  and a green **CI** check, and a tag `v*` is never moved or deleted. `make github-settings` and
  `make rulesets` send the settings and the rulesets to GitHub, `make rulesets-check` compares them.
- The documents: a README with the design and the roadmap, `CONTRIBUTING.md` as the manual of the
  repository, `SECURITY.md`, `CODE_OF_CONDUCT.md`, `docs/ARCHITECTURE.md`, and one record per decision
  in `docs/adr/`.
- The social preview of the repository: one page, drawn by `make social` into an image per theme, dark
  and light.
- The first types of the pipeline, in a package laid out in layers: a posting as a source gives it, with
  a content hash that says whether it changed; the port a connector implements, `Source`; and the errors
  of a source, each with a name. The package gets its first dependency, pydantic.
- The settings: the tokens are read from the environment, the watchlist and the profile from two private
  TOML files of `conf/local/`, or of the folder `HUSTLEOPS_CONFIG_DIR` names. A file that does not fit
  is refused with the line and the reason of each mistake. The repository shows an invented example of
  each file in `conf/example/`, and the names of the variables in `.env.example`.
- The HTTP client every connector will read its source through
  (`hustleops.adapters.http_client`, on httpx2): it names the project and its address in each request,
  waits a limited time, asks again up to three times with a growing wait, obeys the `Retry-After` of a
  source up to a minute and leaves a second between two requests to one host. No test calls the
  network: a fixture refuses every connection.
- The first connectors: Greenhouse, Lever and Ashby, each read at the address it documents for the
  postings of a company. A company of the watchlist names one of them as its `connector` and gives
  its settings: `board` for Greenhouse and Ashby, `site` for Lever, with `instance = "eu"` for a
  company Lever hosts in Europe. A connector the package does not have, or a setting it does not ask
  for, is refused when the watchlist is read, with its line. An answer with a posting that cannot be
  read is refused whole, and a source that does not answer has an error of its own,
  `SourceUnavailableError`.
- Three more connectors: SmartRecruiters, Recruitee and Teamtailor, each read through what it documents
  without a key. SmartRecruiters is read through its Posting API: `company` names the company, the
  list is read page after page and each posting at its own address, and `country = "fr"` keeps the
  reading to one country. Recruitee and Teamtailor are read on the career site of the company, named
  by its host in `site`, after its `robots.txt`: the Careers Site API of the first, the RSS feed of the
  second, read through defusedxml. A company that takes several requests is read whole or refused. An
  identifier SmartRecruiters does not know reads as an empty board, and Recruitee asks for a token of
  the company from 10 February 2027.
- Plainer refusals. The reason a posting cannot be read is a sentence of the project,
  `posting 2 (id 4102): text: this text is empty`, where it was one of pydantic. One reading of a
  watchlist lists what its shape and its connectors refuse: a key written wrong in one company no
  longer hides the connector nobody wrote in another.
- The store: the postings are kept in PostgreSQL, through a port, `Store`, and its adapter on psycopg,
  in plain SQL. A posting collected twice is kept once; one whose content changed gets a new version
  and keeps the others; one its source no longer returns is marked as gone, and no longer is when it
  comes back. A run is kept with what it read for each company: how many postings, and how many of them
  new, changed, gone and back, or the error of the source and its reason.
- `hustleops migrate`, which gives the database of `HUSTLEOPS_DATABASE_URL` its schema: the migrations
  are SQL files of the package, applied in order, each one once. `make db` starts a PostgreSQL 18 with
  Docker Compose and migrates it; `make db-stop` stops it. The tests of the store run against a real
  PostgreSQL, on a laptop and in CI, in databases they create and drop.
- `hustleops collect`, the first step of the pipeline: it reads each company of the watchlist at its
  source, keeps its postings in the database and prints one line per company, with the postings read
  and those that are new, changed, gone and back. A company that cannot be read does not stop the
  others: it is reported with the name of the error and its reason, with the number of runs in a row it
  has not been read and the moment it last was. `--company` and `--source` read a part of the
  watchlist. The exit code is `0` when every company was read, `1` when one was not, `2` when the run
  was asked wrong and `3` when the database could not be used. A board that loses half of its postings
  at once is pointed at with a warning.
- An answer that gives one identifier to two postings is refused whole, as an answer with a posting
  that cannot be read is.
- The client reads the `robots.txt` of the site of a company before it asks an address there, by the
  rules of RFC 9309, once for a run: an address the file forbids is not asked, and the company is
  reported as refused. A `Crawl-delay` is kept up to a minute. A host a source documents for programs
  is asked as before.

### Fixed

- A wheel and a source archive built on macOS no longer carry the `.DS_Store` files Finder writes into
  the folders of the package.

[Unreleased]: https://github.com/DmytroPalahin/job-search-agents/commits/main
