# 🤝 Contributing

Thank you for helping HustleOps: a bug report, a job source to collect, a better prompt or a fix of the
tooling are all welcome. This file is also the manual of the repository: how it is built, checked,
protected and released.

| To | Read |
| --- | --- |
| fix a bug or add a feature | [Ground rules](#-ground-rules), [Style guide](#-style-guide), [Issues and pull requests](#-issues-and-pull-requests) |
| work on the tooling | [Development setup](#-development-setup), [Automation](#-automation), [Dependencies](#-dependencies) |
| write a commit or a release | [Commit messages](#-commit-messages), [Changelog and releases](#-changelog-and-releases) |
| understand a refusal of GitHub | [Branch and tag rules](#-branch-and-tag-rules), [Security settings](#-security-settings) |
| get out of an error | [Troubleshooting](#-troubleshooting) |

## 🧭 Ground rules

- **Nothing private in a commit.** A profile, a list of companies, an application, a token or a recorded
  answer that names a real person never enters the repository, its tests or an issue. Examples are
  invented, and a recorded answer of a source is trimmed to postings that are public.
- **Polite to the sources.** A connector reads what a source lets a program read: a public API, a JSON
  address its own page calls, a feed. It names itself, keeps to the limits of the source and stops when
  it is refused. LinkedIn is not scraped, and no application is ever sent by the program.
- **A model only where a rule cannot do the work.** Collection, deduplication and delivery are plain
  code. A call of a model has a purpose a test can name, a cost that is counted and a trace.
- **A behaviour has a test, an agent has an evaluation.** A fixed bug comes with the test that reproduces
  it. A change of a prompt or of an agent comes with its result on the evaluation set.
- **A decision is written down.** A choice that shapes the project (a dependency, a storage, a protocol)
  gets a record in [`docs/adr/`](docs/adr/README.md), in the pull request that makes it.

## 📐 Style guide

| Element | Convention |
| --- | --- |
| Python arguments | by keyword wherever the signature allows: `text.split(sep="\n")` |
| Python variables | a computed value gets its type where it is assigned: `rows: list[str] = []` |
| Docstrings and comments | what the code is for and why, in plain English; not what the next line does |
| Tests | named as a sentence that is true when the test passes: `test_the_version_is_printed` |
| Headings of a document | one emoji that needs no U+FE0F variation selector, then the title |
| Warnings in a document | GitHub alerts: `> [!TIP]`, `> [!NOTE]`, `> [!IMPORTANT]`, `> [!WARNING]`, `> [!CAUTION]` |
| Line length | 88 columns for Python, as Ruff formats it; 110 for prose |

Headings with an emoji such as ⚙️ or 🏷️ carry an invisible U+FE0F character that ends up in the GitHub
anchor and breaks links. Use emoji that are complete without it, such as 🔧 or 🔖: a test refuses the
others.

## 🧰 Development setup

Requirements: [uv](https://docs.astral.sh/uv/), Git and GNU Make. uv brings Python 3.14 itself when the
machine does not have it. Some targets need more: `make db` needs [Docker](https://docs.docker.com/get-started/get-docker/)
with Compose, `make links` [lychee](https://lychee.cli.rs/), `make social` Google Chrome or Chromium, and
the targets that talk to GitHub [`gh`](https://cli.github.com/) and `jq`.

```bash
make setup                                       # Python environment and Git hooks
make db                                          # a PostgreSQL in Docker, with the schema of the package
make check                                       # the Lint and Test jobs of CI: the three lines below
make lint                                        # every hook on every file, except the tests
make commits                                     # the messages of the commits the branch adds to main
make test                                        # the tests; make coverage adds what they do not reach
make db-stop                                     # stop the PostgreSQL; its volume keeps what it holds
make build                                       # dist/: the wheel and the source archive of the package
make links                                       # every link of the documents, requested
make social                                      # social-preview/social-preview-{dark,light}.png
make help                                        # every target
```

The architecture of the project is described in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

### Python tooling

The repository is a [uv](https://docs.astral.sh/uv/) project. The package lives in `src/hustleops`, the
checks the repository wrote for itself in `tools/`, the tests of both in `tests/`. `pyproject.toml` lists
the packages and holds the settings of Ruff, ty, pytest and coverage, `uv.lock` pins every version, and
`.python-version` sets the Python of the environment, Python 3.14. The code is written for 3.12 and later
(`requires-python`): ty and Ruff check it against 3.12, and CI runs the tests on 3.12, 3.13 and 3.14.
`uv run` brings `.venv` in line with `uv.lock` before it runs a command: there is no environment to
activate.

```bash
uv run hustleops --version                       # the command line of the package
uv run ruff check                                # lint: reports, modifies nothing
uv run ruff check --fix                          # ... and repairs what is safe
uv run ruff format                               # formatting
uv run ty check                                  # types
uv run pytest                                    # the tests
uv run pytest --cov                              # ... with the branch coverage of src/ and tools/
```

- `pyproject.toml` is the maintainer's uv template, the same in every Python project and in the editor.
  Every rule, setting and per-file section stays, also those for kinds of files this repository does not
  have, so a diff with the template shows only what differs here: the metadata, the packages, the
  command of the package, what a build leaves out, `print` allowed in `tools/`, the folder pytest imports
  `tools` from and the sources of the coverage.
- A build copies the folder of the package, not what git tracks: the build backend leaves out the caches
  of Python by itself, and `[tool.uv.build-backend]` adds the `.DS_Store` of Finder. A test builds the
  wheel and the source archive from a folder that holds such files, and reads what they carry.
- An exception for one line is written on that line, with its reason above. The code has none today.
- Every function has typed arguments and a typed return: Ruff requires it (the `ANN` rules), and the
  package ships its types (`py.typed`). ty checks each of them.
- pytest turns every warning into an error and refuses an unknown marker or option.
- The version of the package is the one of the latest release, `0.0.0` until the first:
  `hustleops --version` reads it from the installed package.

### Recorded answers

No test calls the network: a fixture of `tests/conftest.py` refuses, for every test, to open a connection
or to look up a name. A connector is tested on answers kept in the repository, one file per answer of a
source, and every one of them is invented
([ADR-0018](docs/adr/0018-the-answers-the-tests-read-are-invented.md)): no real company, posting or
person is committed, and none is pasted into an issue or a pull request.

| What | Where |
| --- | --- |
| The body of an answer, as the source sends it | `tests/answers/<connector>/<case>.json`; `.xml` for a feed, `.txt` or `.html` for a body that is neither |
| The cases every connector has | `usual`, `empty`, `unknown-company`, `no-place` |
| The answers of a source that gives each posting at an address of its own | `tests/answers/smartrecruiters/postings/<id>.json`, one for each posting a recorded list names |
| The addresses an answer in `.xml` or `.html` links to, which the link check would follow | a host whose first name ends with `-example`: `.lychee.toml` leaves these out |
| The status of the answer, and the address it is expected at | the test that gives the answer to the client |
| The script that answers in place of the network, and the clock that counts the waits | `Script`, `Clock` and `a_client` in `tests/fakes.py` |
| A connector on that script, the company of the example it is asked for, and the body of a recorded answer | `a_connector`, `example_company` and `recorded` in `tests/fakes.py` |
| Several sources at once, each host answering from a script of its own | `Hosts` in `tests/fakes.py` |
| A source that answers by address, for code that asks more than one: the rules of a site, then its postings | `Routes` and `a_client_on` in `tests/fakes.py` |
| The board of the example company at a source: its postings, which a test changes, and the answers of the source around them, at every address the connector asks | `Board`, `a_board` and `BOARDS` in `tests/boards.py` |
| A connector on a source that makes one reply to whatever it is asked, after the rules of its site | `a_connector_told` in `tests/boards.py` |
| What every connector owes the port, checked for each one of the registry | `tests/test_connectors.py` |
| Which key of a source becomes which field | `tests/test_<connector>.py` |

To record an answer, or to renew one after a source changed its shape:

1. Read a real answer once, by hand, into a folder outside the repository. Take a company the source
   names in its own documentation, not one of your watchlist:

   ```bash
   curl --silent --show-error --output "$TMPDIR/answer.json" "<the address the source documents>"
   ```

2. Trim it. Keep the two or three postings the case needs, and for each of them every key, the type of
   every value and the form of every date and address, also what looks useless (a `null`, an empty
   list): this is what a connector meets. Long texts are cut to a few sentences that keep their markup.
3. Replace everything real: the company, by one of
   [`conf/example/watchlist.toml`](conf/example/watchlist.toml); the titles, the texts and the places;
   the names and the mail addresses of people; the identifiers; the part of each address that names the
   company. The host of the source stays, so that the address has the form the source writes.
4. Write the file under the name of its case, and the test that reads it: what the connector returns for
   this answer, field by field. A new source also gets its `Board` in `tests/boards.py`, with the
   addresses its documentation gives for the company of the example: the shared tests read it.
5. Delete the real answer, and say in the pull request, under **What no check covers**, what was compared
   with a real answer and what was taken from the documentation alone.

Nothing compares an invented answer with its source again: when a source changes, a person reads a real
answer and renews the file.

### The database

The store is PostgreSQL, and its tests run against a real one
([ADR-0025](docs/adr/0025-the-store-is-tested-on-a-real-postgresql.md)). [`compose.yaml`](compose.yaml)
describes it: PostgreSQL 18, on `127.0.0.1:54320`, with the user, the password and the database
`hustleops`. It holds nothing private, which is why its password is written in the repository.

```bash
make db                                          # start it, wait until it answers, apply the migrations
uv run pytest tests/test_store.py                # the tests of the port, on PostgreSQL and in memory
make db-stop                                     # stop it; `docker compose down --volumes` also empties it
```

| What | Where |
| --- | --- |
| What every store owes the port, checked on PostgreSQL and on the store in memory | `tests/test_store.py` |
| What is particular to PostgreSQL: the address, the migrations, what the tables hold | `tests/test_postgres.py` |
| The store in memory a test of a step uses in place of a database | `MemoryStore` in `tests/fakes.py` |
| What a run does with a source or a store that fails, on a source and a store that answer from a script | `tests/test_collect.py` |
| `hustleops collect` on the example watchlist: the invented answers in place of the network, a database of the tests, and what README.md shows it printing | `tests/test_cli_collect.py` |
| The fixtures: a database with nothing in it, one at the schema of the package, the store on it | `empty_database`, `migrated_database` and `postgres_store` in `tests/conftest.py` |
| Where the server of the tests is, and the databases they create and drop | `tests/database.py` |
| That `compose.yaml`, the workflow, the Makefile and `.env.example` name the same database | `tests/test_database.py` |

- **The tests own their databases.** They create each one they use on the server, under a name that
  starts with `hustleops_test_` and ends at random, and drop it when the run ends. They never read
  `HUSTLEOPS_DATABASE_URL`: a database that holds real postings is out of their reach.
- **Without a server**, these tests are skipped, and the last lines of `make test` say so, with the
  command that starts one. In CI they fail instead: the Test job has a PostgreSQL beside it.
- **Another server.** `HUSTLEOPS_TEST_DATABASE_URL` names one in place of the one of `compose.yaml`: an
  address with a user that may create a database. Write its host as a number (`127.0.0.1`): the driver
  looks a name up through Python, which no test may do.
- **A database of your own.** `HUSTLEOPS_DATABASE_URL` is the address the commands read, and
  `uv run hustleops migrate` gives that database the schema. `make db` does not read it: it always
  migrates the database of `compose.yaml`.

To change the schema, write a migration
([ADR-0023](docs/adr/0023-migrations-are-sql-files-applied-in-order.md)):

1. Add the next file to `src/hustleops/adapters/postgres/migrations/`, named `NNNN_a_few_words.sql`:
   the number that follows the last one, in four digits, then lower-case words. It may hold several
   statements, and runs in one transaction.
2. Never edit a migration that is on `main`: a database that was given it refuses the package from then
   on. What it got wrong is corrected by the next one.
3. Change the statements of `src/hustleops/adapters/postgres/store.py` and the store in memory together:
   the tests of the port run on both.
4. Run `make db`, which applies it to your database, then `make test`. The tests start from a database
   with nothing in it and apply every migration.

### Editor settings

[`.editorconfig`](.editorconfig) tells the editor how each kind of file is written, so that a file is already
right when it is saved and the hooks have nothing to repair:

| Files | Indentation |
| --- | --- |
| `Makefile` | a tab |
| `.py`, `.toml` | four spaces |
| `.yml`, `.json`, `.md` | two spaces |

- Every text file is UTF-8 with `LF` line endings, ends with one newline and has no space at the end of a
  line. In Markdown the spaces stay: two of them are a line break.
- The file is the maintainer's template, the same in every project. Its `job-search-agents` section, below
  the general ones, holds what differs here: the line length of the Python code (88 columns, as Ruff) and
  of the prose (110).
- It sets what the Tab key inserts and what the editor does when it saves; it does not re-indent the lines
  that exist.
- GitHub, the JetBrains editors, Neovim and Xcode read it on their own; VS Code needs the
  [EditorConfig extension](https://marketplace.visualstudio.com/items?itemName=EditorConfig.EditorConfig).

```bash
uvx editorconfig "$PWD/<file>"                   # the rules that apply to a file
uvx --from editorconfig-checker ec -disable-indent-size -disable-max-line-length  # every tracked file
```

### Pre-commit hooks

`make setup` installs the hooks of [`.pre-commit-config.yaml`](.pre-commit-config.yaml). git runs them at
three moments: before each commit, on the files of the commit; on its message; and before a push, for the
tests. `make lint` and CI run them on every file.

| Hook | What it checks | Repairs the file |
| --- | --- | :---: |
| `check-yaml`, `check-toml`, `check-json`, `check-xml` | the syntax of the workflows, the issue forms, `dependabot.yml`, `pyproject.toml` and the rulesets | no |
| `check-merge-conflict`, `check-case-conflict`, `check-illegal-windows-names` | a conflict marker left in a file; two names that differ only by case; a name Windows cannot write | no |
| `check-symlinks`, `destroyed-symlinks`, `check-executables-have-shebangs`, `check-shebang-scripts-are-executable` | a link that leads nowhere or became a file; a script that cannot be started | no |
| `check-added-large-files` | a file over 1 MB, among all the tracked files: a build belongs in a release, never in a commit | no |
| `detect-private-key`, `gitleaks` | a private key in a file; a password, a token or a key in the changes of the commit | no |
| `fix-byte-order-marker`, `end-of-file-fixer`, `mixed-line-ending`, `trailing-whitespace` | UTF-8 without a mark, one newline at the end of a file, `LF` line endings, no space at the end of a line (in Markdown two stay: a line break) | yes |
| `markdownlint-cli2` | the Markdown rules of `.markdownlint-cli2.yaml` | no |
| `check-github-workflows`, `check-dependabot`, `check-github-issue-forms`, `check-github-issue-config` | the workflows, `dependabot.yml` and the issue forms against the schemas of GitHub; the hooks of the same family for files this repository does not have find nothing to read | no |
| `check-github-workflows-require-timeout` | every job of a workflow has a `timeout-minutes` | no |
| `actionlint` | the syntax and the expressions of the workflows, and the shell of their `run` steps, read by shellcheck | no |
| `zizmor` | the security of the workflows, of `dependabot.yml` and of the hooks file | no |
| `shellcheck` | the shell scripts of the repository, when it has one | no |
| `uv-lock` | `uv.lock` follows `pyproject.toml` | yes |
| `ruff-check`, `ruff-format` | lint and formatting of the Python code | yes |
| `ty` | the types, when the commit has Python code, `pyproject.toml` or `uv.lock` | no |
| `changelog` | `CHANGELOG.md` follows Keep a Changelog | no |
| `commit-msg` | the message of the commit ([convention](#-commit-messages)); `make commits` reads the commits of a whole branch | no |
| `pytest` | the tests, before a push that carries a file they read: code, the examples of `conf/` and `.env.example`, `.gitignore`, workflows, rulesets, issue forms, the social preview, the hooks file, the `Makefile`, `.python-version`, Markdown | no |

- A hook that repairs a file stops the commit: look at the change, `git add` it and commit again.
- Ruff, ty and pytest run with `uv run`: their versions are the ones of `uv.lock`, the same in the
  editor, in `make` and in CI. actionlint starts through `uv run` too, and so reads the `run` steps with
  the shellcheck of `uv.lock`.
- The other hooks come from their own repositories, at the `rev` written in the file. pre-commit builds
  each one in its own environment the first time, and downloads Node (markdownlint) and Go (actionlint)
  when the machine has none.
- `make lint` runs every hook on every file except `pytest`, which `make test` runs, and `commit-msg`,
  which reads one message: `make commits` reads those of the commits the branch adds to `main`.
  `make check` runs the three, as the Lint and Test jobs of CI do. In CI, zizmor also asks GitHub whether
  a pinned action has a known vulnerability.
- `git commit --no-verify` skips the hooks, and a commit made in the web editor of GitHub never meets
  them: CI runs them on the pull request, the messages of its commits included.
- Two hooks find nothing in CI. `check-merge-conflict` only reads the files of a merge or a rebase in
  progress, and `gitleaks` the changes staged for a commit: nothing is staged in CI. Secret scanning and
  push protection of GitHub read the pushed commits instead ([Security settings](#-security-settings)).

### Social preview

The image a link to the repository shows when it is shared. One page,
[`social-preview/social-preview.html`](social-preview/social-preview.html), gives one PNG per theme:

```bash
make social                                      # dark and light
make social THEME=dark                           # one theme
```

- Output: `social-preview/social-preview-dark.png` and `social-preview-light.png`, 2560 × 1280 px (twice the
  1280 × 640 px GitHub recommends), under the 1 MB GitHub accepts. `make social` checks both figures, and a
  test checks them on the committed images.
- The texts are in the `<body>` of the page. Its sentence, the steps of its pipeline and the three
  decisions of its posting are those of `README.md`: a test fails when one of them changes in one place
  only. The posting it shows is invented.
- A colour is written in one of the two palettes at the top of the style sheet, dark (`:root`) and light
  (`:root:target`), and nowhere else. The tests compute the contrast of each text on what it is written
  on: 4.5:1 or more, in both themes.
- The page loads nothing and moves nothing, so one page gives one image. Chrome is asked for less motion
  all the same (`STILL` in `tools/chrome.py`): a page that would move is drawn as it ends.
- The page asks for the fonts of the system. On a Mac they are San Francisco: the committed images are
  drawn on one. Build both themes on the same machine.
- The image is uploaded by hand, GitHub has no API for it: **Settings > General > Social preview > Edit >
  Upload an image**. The dark theme is the one in use.

## 🔀 Issues and pull requests

Every change starts with an [issue](https://github.com/DmytroPalahin/job-search-agents/issues) and reaches
`main` through a pull request, whoever makes it:

```bash
gh issue create                                  # 1. the issue: what is wrong, what is proposed
git switch -c fix/a-posting-without-a-place      # 2. a branch from an up-to-date main: <type>/<what>
git commit -m "🐛 fix(cli): print the help"      # 3. small commits, one topic each
git push -u origin fix/a-posting-without-a-place # 4. the branch on GitHub
gh pr create                                     # 5. the pull request, from its template: CI starts
gh pr merge --merge --delete-branch              # 6. once CI is green: merge, delete the branch
git switch main && git pull                      # 7. main, with the merge
```

- **New issue** on GitHub (`gh issue create --web`) offers a form for each kind of change: a bug, a
  feature, a job source to collect, the tooling and the repository. An issue says what is wrong today
  (**Problem**), what is proposed (**Proposal**), and what can be checked once it is done (**Done when**).
- Without write access, fork the repository first (`gh repo fork --clone`) and stop at step 5: the
  maintainer merges.
- The pull request names the issue it closes (`Closes #123`); one pull request may close several related
  issues. Its template has four parts: **What changes**, **Checks**, **What no check covers** and
  **Documentation**.
- Add a line to `CHANGELOG.md` under `## [Unreleased]`.
- Run `make check` before the push, then fill in the template of the pull request.
- CI builds the package for every pull request: the wheel and the source archive are in the artifacts of
  the run.

## 🤖 Automation

The checks of the repository run in three places, each one a safety net for the one before: the hooks
before a commit and a push, CI on a pull request, and the same jobs again before a release.

| When | What runs | Configured in |
| --- | --- | --- |
| Before each commit, on the files of the commit; before a push, the tests | the [pre-commit hooks](#pre-commit-hooks), once `make setup` has installed them | [`.pre-commit-config.yaml`](.pre-commit-config.yaml) |
| On every pull request, and on each push to `main` | **Lint**: the hooks on every file, and the messages of the commits of the pull request; **Test**: the tests on Python 3.12, 3.13 and 3.14, each with a PostgreSQL beside it, with the coverage in the summary of the run; **Build the package**: the wheel and the source archive, the wheel installed alone and its command run, both kept 14 days with the run; **CI**: one result for the whole run, [required to merge](#-branch-and-tag-rules) | [`ci.yml`](.github/workflows/ci.yml) |
| On a pull request that changes a Markdown file, and every Monday | the links and the anchors of the documents, with lychee; [`.lychee.toml`](.lychee.toml) lists the few addresses it leaves out | [`links.yml`](.github/workflows/links.yml) |
| On a version tag (`vX.Y.Z`) | the jobs of `ci.yml` and, once they all passed, **Publish the release**: `make release-check` on the tag, then the wheel and the source archive, their provenance attestation and the notes of `CHANGELOG.md` | [`release.yml`](.github/workflows/release.yml) |
| On the 1st and the 15th of the month | Dependabot: pull requests for the GitHub Actions, the Python packages, the hooks and the image of PostgreSQL | [`dependabot.yml`](.github/dependabot.yml) |

- The local commands repeat CI: `make lint` and `make commits` are the Lint job, `make test` the Test job
  (`make coverage` prints what CI adds to the summary), `make build` the build, and `make links` the link
  check. The Test job has a PostgreSQL beside it; `make test` has one once `make db` started it, and
  skips [the tests of the store](#the-database) otherwise.
- A link between two files of the repository, or to one of their headings, is also read by a test,
  without the network: `make test` fails on a renamed file or section before lychee requests anything.
- Every action of the workflows is pinned to a commit hash, with its version in a comment
  (`uses: actions/checkout@<hash> # v7.0.1`): a tag can be moved to other code, a commit cannot. `make test`
  checks it, and GitHub refuses a run that calls an action by tag ([Security settings](#-security-settings)).
- The workflows are checked like the code: actionlint and zizmor are two of the
  [hooks](#pre-commit-hooks), and `make test` reads what no pull request runs: a release that waits for
  the checks, and two concurrency groups that would cancel it if they were equal.
- Each workflow starts with `permissions: {}`, and each job asks for what it needs. The job that publishes
  uses no cache: nothing in a release comes from an earlier run.
- A run that fails sends an email; the **Actions** tab shows the failing step and its output. CI and
  Links can also be started by hand from that tab.
- The files of a release carry a provenance attestation: for a downloaded file,
  `gh attestation verify <file> --repo DmytroPalahin/job-search-agents` says whether the *Release*
  workflow of this repository built it.

## 🔒 Branch and tag rules

Two [rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets)
of GitHub protect the repository. The files of [`.github/rulesets/`](.github/rulesets) are the reference;
GitHub holds a copy of each.

| Ruleset | Applies to | What it enforces |
| --- | --- | --- |
| [`main.json`](.github/rulesets/main.json) | `main` | a change arrives through a pull request whose **CI** check passed, on a branch up to date with `main`; its commits are [signed](#signed-commits); no force push, no deletion |
| [`release-tags.json`](.github/rulesets/release-tags.json) | the tags `v*` | a release tag is never moved or deleted |

- `git push` to `main` is refused, for the owner too: a commit made on `main` by mistake moves to a branch
  with `git switch -c <branch>`.
- **CI** is the last job of [`ci.yml`](.github/workflows/ci.yml): it passes when every other job of the run
  passed, and it is the only required check. The other jobs can be renamed or split freely; `make test`
  checks that the ruleset and the workflow still name the same job, and that the workflow runs on every
  pull request.
- **CI** must be reported by GitHub Actions (`integration_id` 15368, in the file, is its application): a
  status of the same name sent by another tool does not count.
- The branch of a pull request must hold the last commit of `main`: **CI** has then checked exactly what
  the merge gives. When `main` moved in the meantime, `gh pr update-branch` or the button **Update branch**
  merges `main` into the branch, and CI runs again.
- No approving review is required: the repository has one maintainer, and GitHub does not let the author
  of a pull request approve it. The checks take the place of the review.
- The owner can merge a pull request before its checks pass (bypass "for pull requests only"): for an
  emergency, not as a habit.
- A merge commit keeps the commits of the branch, "Squash and merge" makes one of them. "Rebase and merge"
  is switched off: GitHub cannot sign the commits it rewrites.
- GitHub deletes the branch of a merged pull request (setting **Automatically delete head branches**).
- A release tag that points to the wrong commit is not moved: the fix gets the next patch version.

To change a rule: edit the file, merge it, then send it to GitHub (`gh` and `jq` are needed).

```bash
make rulesets                                    # update each ruleset on GitHub, or create it
make rulesets-check                              # compare what GitHub holds with the files
```

GitHub writes every option of a rule in its copy, the ones a file leaves out too, with their default
value. The files therefore list them all: a line of the comparison is then a real difference.

### Signed commits

`main` only takes signed commits, which GitHub shows as **Verified**. Anyone can write a name and an email
in a commit; a signature proves that the commit comes from the holder of a key.

```bash
gpg --list-secret-keys --keyid-format=long       # 1. the key: its id follows the "/" of the line "sec"
git config --global user.signingkey <key-id>     # 2. git signs with this key
git config --global commit.gpgsign true          # 3. every commit is signed, without -S
gpg --armor --export <key-id>                    # 4. the public key, to add on GitHub
git log --format='%h %G? %s' -5                  # 5. check: G is a valid signature, N is none
```

- Steps 1 to 4 are done once per machine. Without a key yet, GitHub explains how to
  [create one](https://docs.github.com/en/authentication/managing-commit-signature-verification/generating-a-new-gpg-key);
  an SSH key can sign as well (`gpg.format ssh`). The public key goes in **Settings > SSH and GPG keys**.
- The email of the key, the `user.email` of git and a verified email of the GitHub account must be the
  same: otherwise GitHub shows **Unverified**, and the pull request cannot be merged.
- GitHub signs the commits it makes itself: the merge commit of a pull request, a "Squash and merge", the
  commits of Dependabot. Step 5 shows `E` for them, since the key of GitHub is not on the machine.
- A contributor without a key can still open a pull request. GitHub then refuses to merge it, "Squash
  and merge" included: the rule reads the commits of the branch, not only the one the merge makes. The
  maintainer signs them again on the branch, or merges with the bypass of the owner.

## 🔐 Security settings

Seven settings of GitHub complete the rulesets. They are kept on GitHub only, not in a file: this table is
their reference, and `make github-settings` applies them, with the description, the topics and the merge
methods of the repository.

| Setting | What it does | Where, in **Settings** |
| --- | --- | --- |
| Secret scanning | GitHub reads the repository, its history included, and opens an alert for each token or key it recognises | **Advanced Security > Secret Protection** |
| Push protection | a `git push` that carries such a secret is refused; the message gives the commit, the file and the line | **Advanced Security > Secret Protection > Push protection** |
| Dependabot security updates | a pull request as soon as a dependency has a known vulnerability, without waiting for the scheduled run | **Advanced Security > Dependabot security updates** |
| Private vulnerability reporting | the form [`SECURITY.md`](SECURITY.md) sends a reporter to: the report stays private until the fix is released | **Advanced Security > Private vulnerability reporting** |
| Require actions to be pinned to a full-length commit SHA | GitHub refuses a run whose workflow calls an action by tag or by branch | **Actions > General > Actions permissions** |
| Workflow permissions: Read repository contents and packages permissions | the token of a run can only read the repository, unless a job asks for more | **Actions > General > Workflow permissions** |
| Allow GitHub Actions to create and approve pull requests: off | no workflow can open a pull request or approve one | **Actions > General > Workflow permissions** |

- All seven are free for a public repository. The security updates need **Dependabot alerts**, on as well.
- The `detect-private-key` and `gitleaks` hooks read a commit before it is made; secret scanning and push
  protection read what is pushed, and know the tokens of many services (GitHub, cloud providers, model
  providers, package registries).
- A refused push never reached GitHub: remove the secret from the file, `git commit --amend --all` when it
  is in the last commit, then push again. A secret named by an alert is already public: revoke it at its
  service first, then remove it.
- The rule on pinned actions repeats on GitHub what `make test` checks before the push.
- Each workflow also declares its permissions itself (`permissions: {}` at the top of the file, then what
  each job needs): the setting of GitHub is the safety net for a workflow that would not.
- The repository stores no secret: the workflows only use the token of their run, which expires when the
  job ends. The tokens the agents need (a model provider, a bot, a tracker) live on the machine that runs
  them, never in a commit.
- A pull request from a fork gets a read-only token, whatever its workflow asks for.

To read them:

```bash
gh api repos/DmytroPalahin/job-search-agents --jq .security_and_analysis
gh api repos/DmytroPalahin/job-search-agents/private-vulnerability-reporting
gh api repos/DmytroPalahin/job-search-agents/actions/permissions
gh api repos/DmytroPalahin/job-search-agents/actions/permissions/workflow
```

## 📦 Dependencies

Every dependency is pinned, and [Dependabot](.github/dependabot.yml) proposes the updates:

| Kind | Pinned in | Updated by hand with |
| --- | --- | --- |
| Python packages: the package depends on pydantic, httpx2 and psycopg; the `dev` tools are Ruff, ty, pytest with pytest-cov, pre-commit, markdown-it-py and shellcheck | `pyproject.toml` (lowest versions) and `uv.lock` (exact versions and hashes) | `uv lock --upgrade` |
| GitHub Actions | the workflows: a commit hash, with the version in a comment | the hash and the comment of each `uses:` line |
| Hooks of other repositories: pre-commit-hooks, gitleaks, markdownlint-cli2, check-jsonschema, actionlint, zizmor, shellcheck, uv | the `rev` of `.pre-commit-config.yaml` | `uv run pre-commit autoupdate` |
| The image of PostgreSQL | `compose.yaml` and the Test job of `ci.yml`: a version and the digest of the image | both lines; `docker buildx imagetools inspect postgres:<version>` prints the digest |

- Dependabot runs on the 1st and the 15th of each month and opens at most one pull request per kind. A
  version is proposed once it is seven days old: a compromised release is usually withdrawn sooner.
  Security updates do not wait for these dates.
- Its commits read `👷 build(deps): …`. Merge a pull request of Dependabot once its checks are green; the
  ruleset of `main` then asks to bring the next one up to date with `main` (the button "Update branch").
- Add or remove a Python package with `uv add <package>` or `uv remove <package>` (`--dev` for a tool): uv
  writes `pyproject.toml` and `uv.lock`. Never edit `uv.lock` by hand.
- A new dependency of the package is a decision: say in the pull request what it replaces and what it
  costs, and write a [record](docs/adr/README.md) when it shapes the project.
- CI sets `UV_LOCKED=1`: uv installs exactly the versions of `uv.lock`, and fails when the file no longer
  matches `pyproject.toml` (`uv lock --check` says the same locally).
- `make update` runs the two commands of the table.
- Dependabot moves the image of `compose.yaml` and does not read the workflow: in its pull request,
  write the same image in the Test job of `ci.yml`, where a test fails until the two agree. It proposes
  no new major version of PostgreSQL, whose files the former one does not read: that move is a pull
  request of its own, with a record.
- Dependabot proposes no new Python. One comes out each October: move to it in a pull request of its own,
  once the packages and the tools support it, with `uv python pin <version>`, and add it to the versions
  the Test job runs and to the classifiers of `pyproject.toml`. `make check` then fails until this guide
  and `docs/ARCHITECTURE.md` name the new version. `requires-python` and Ruff's `target-version` stay at
  3.12, the bound of the maintainer's template: raise the two together, and only to use a feature of a
  newer Python.

## 📝 Commit messages

A commit subject is one emoji for the type of the change, then the type with its scope in brackets, then a
short summary in English, in the imperative. The form is that of
[Conventional Commits](https://www.conventionalcommits.org); the `commit-msg` hook checks it.

```text
🐛 fix(cli): print the help when no command is given
```

| Emoji | Type | Use it for | Example |
| :---: | --- | --- | --- |
| ✨ | `feat` | a new command, source, agent or setting | `✨ feat(cli): add the collect command` |
| 🐛 | `fix` | a bug of the package or of a tool, a broken build | `🐛 fix(changelog): read a version without a date` |
| ⚡ | `perf` | faster or cheaper, same result | `⚡ perf(collect): request the sources in parallel` |
| ♻️ | `refactor` | restructured code, same behaviour | `♻️ refactor(cli): build the parser in one place` |
| ✅ | `test` | tests only | `✅ test(workflows): keep the promises of the workflows` |
| 📝 | `docs` | the documents of the project | `📝 docs(contributing): list the hooks` |
| 🎨 | `style` | formatting, no change of meaning | `🎨 style(tools): sort the imports` |
| 👷 | `build`, `ci` | the `Makefile`, the hooks and the dependencies; the workflows and Dependabot | `👷 ci(release): publish a version tag as a GitHub release` |
| 🔧 | `chore` | configuration and housekeeping | `🔧 chore(rulesets): keep the rules of main as files` |
| 🚀 | `chore(release)` | a release commit | `🚀 chore(release): 0.1.0` |
| ⏪ | `revert` | a revert | `⏪ revert(cli): restore the former help` |

| Scope | What it covers |
| --- | --- |
| `cli`, or a module of `src/hustleops` by its name | the package |
| `conf` | the examples of the private files, and `.env.example` |
| `tools`, `changelog`, `social`, `tests` | the tools of `tools/`, or one of them by its name; the social preview; the tests |
| `readme`, `contributing`, `architecture`, `adr`, `security` | the documents of the project |
| `make`, `hooks`, `deps`, `pyproject` | the `Makefile`, the hooks, `uv.lock` with the `dev` tools, the settings of `pyproject.toml` |
| `git`, `editorconfig` | the `.gitignore` and `.gitattributes` of the repository; `.editorconfig` |
| `workflows`, `release`, `links`, `dependabot`, `rulesets` | the workflows, or one of them by its name; `dependabot.yml`; the rulesets |
| `github` | the issue forms, the template of a pull request, `CODEOWNERS` |

- One topic per commit: several small commits rather than one large one.
- One emoji per commit, the same emoji for the same type every time. A breaking change, such as a renamed
  command or setting, adds 💥 after the emoji and `!` after the type: `✨💥 feat(cli)!: …`.
- The hook checks the type, the form and the length of the subject (100 characters at most), and that
  the second line is empty. The emoji and the scope are not required by it: `fix: …` from a contributor
  passes. The messages Git writes itself (`Merge …`, `Revert "…"`, `fixup! …`) pass too.
- Published history is never rewritten to change a message.

## 📓 Changelog and releases

[`CHANGELOG.md`](CHANGELOG.md) follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/): every pull
request adds its lines under `## [Unreleased]`, in `Added`, `Changed`, `Fixed` or `Removed`.

```bash
make changelog                                   # the format of the file, as the hook checks it
make notes VERSION=0.1.0                         # the section of a version: the notes of its release
```

### Versions

[Semantic Versioning](https://semver.org/), applied to what a user of the package relies on: its command
line, its configuration and the data it stores.

| Part | Changes when | Example |
| --- | --- | --- |
| major | a command, a setting or stored data changes in a way that breaks a setup | a renamed command |
| minor | new commands, sources, agents or settings | a connector for another source |
| patch | a fix of the package or of the tooling | a posting read wrong |

Until 1.0.0 a **minor** version may also break a setup: the changelog says so in the section of that
version. A release writes its version in three places: the heading of `CHANGELOG.md`, `version` in
`pyproject.toml`, and `uv.lock`, which repeats it. Between two releases `pyproject.toml` keeps the version
of the latest one, and `0.0.0` before the first.

### Make a release

A release is a pull request like any other change, then a tag on its merge commit:

1. On a branch `chore/release-X.Y.Z`: in `CHANGELOG.md`, rename `## [Unreleased]` to
   `## [X.Y.Z] - YYYY-MM-DD`, add a new empty `## [Unreleased]`, and update the links at the bottom.
2. Set `version = "X.Y.Z"` in `pyproject.toml` and run `uv lock`, then commit the three files:
   `🚀 chore(release): X.Y.Z`.
3. Open the pull request and merge it once CI is green.
4. Tag the merge commit on `main` and push the tag:

   ```bash
   git switch main && git pull
   git log -1                                    # the merge commit of the release, and nothing after it
   make release-check VERSION=X.Y.Z              # the version and its notes, committed, on main
   git tag -s vX.Y.Z -m "HustleOps X.Y.Z"
   git push origin vX.Y.Z
   ```

5. The *Release* workflow first runs the jobs of *CI* on the tagged commit. When they pass, it builds the
   wheel and the source archive, attests their provenance and publishes a GitHub release with the
   changelog section as notes.

A release tag cannot be moved or deleted afterwards ([ruleset](#-branch-and-tag-rules)): run
`make release-check` before `git tag`. It says whether `pyproject.toml` is at that version, whether
`CHANGELOG.md` has its notes, and whether HEAD is a commit of `main`; the *Release* workflow runs it again
before it builds anything. It reads the two files in the folder, and a tag names HEAD: it first refuses
when one of them has a change that is not committed, staged or not. A tag on the wrong commit stays, and
the fix gets the next patch version. The same holds when a check of the release run fails: nothing is
published, and the next version carries the fix.

The package is not sent to PyPI yet. It will be from the first release that collects postings, by a job
of the *Release* workflow that proves its identity to PyPI (Trusted Publishing) and stores no token.

## 🩹 Troubleshooting

A check that fails prints a line that starts with `✗` or `error:`, and `make` ends with a line such as
`make: *** [lint] Error 1`.

### Python, the hooks and the editor

| Symptom | Cause and fix |
| --- | --- |
| The first `git commit` after `make setup` takes minutes | pre-commit builds the environment of each hook, and downloads Node and Go for two of them: once per machine |
| `Failed` and `files were modified by this hook`, on `git commit` | a hook repaired the file: look at the change (`git diff`), `git add` the file and commit again |
| `[ERROR] Your pre-commit configuration is unstaged`, on `git commit` | `.pre-commit-config.yaml` has a change that is not in the commit: `git add` it, or commit it first |
| `✗ '…' does not follow Conventional Commits.`, on `git commit` | the subject has another form than `<type>(<scope>): <subject>` ([Commit messages](#-commit-messages)). Git kept the text: `git commit --edit --file=.git/COMMIT_EDITMSG` opens it again |
| `✗ abc1234: '…' does not follow Conventional Commits.`, in the Lint job or from `make commits` | a commit of the branch has a subject out of the convention: correct it with `git commit --amend` (the last one) or `git rebase -i origin/main` (an older one), then `git push --force-with-lease` |
| `git push` stops on a failing test | the `pytest` hook runs before a push: read the test, fix the code, commit and push again |
| `SKIPPED … no PostgreSQL answers at the address of the tests`, at the end of `make test` | the tests of the store had no server: `make db` starts the one of `compose.yaml` ([The database](#the-database)) |
| `make db` fails: `Cannot connect to the Docker daemon` | Docker is not running: start Docker Desktop, or the daemon |
| `make db` fails: `port is already allocated`, or `address already in use` | another program listens on `127.0.0.1:54320`: stop it, since the port is written in `compose.yaml`, the Makefile and the tests |
| `the database is behind this version of the package (…): run hustleops migrate` | the package has a migration the database was not given: `make db` for the database of `compose.yaml`, `uv run hustleops migrate` for the one `HUSTLEOPS_DATABASE_URL` names |
| `migration … is not the one the database was given` | a migration was edited after it was applied: put it back as it is on `main`, and write the change as the next migration. On the database of `compose.yaml`, `docker compose down --volumes` then `make db` starts again from nothing |
| Ruff lists a problem | `uv run ruff check --fix` repairs what is safe, `uv run ruff format` the formatting; the rest is corrected by hand |
| a line such as `README.md:12 MD012/no-multiple-blanks`, from markdownlint | a rule of [`.markdownlint-cli2.yaml`](.markdownlint-cli2.yaml): the line gives the file, the line number and the rule |
| `✗ CHANGELOG.md: [0.2.0] has no date (## [0.2.0] - YYYY-MM-DD)`, or another line of `make changelog` | `CHANGELOG.md` left the format: a heading is `## [X.Y.Z] - YYYY-MM-DD`, newest first, with its link at the bottom of the file |
| `actionlint … Failed`, on `git commit` | a mistake in a workflow: each message gives the file, the line and the column, and ends with its rule in brackets (`[expression]`, `[job-needs]`, `[shellcheck]`). A code such as `SC2086` is a rule of shellcheck: `https://www.shellcheck.net/wiki/SC2086` explains it |
| `zizmor … Failed`, on `git commit` | a security finding in a workflow, `dependabot.yml` or `.pre-commit-config.yaml`: the message gives the rule in brackets, the line, and a link to the page of the rule. Fix it, or accept it with `# zizmor: ignore[<rule>]` and the reason, on the line it points to |
| ``error: The lockfile at `uv.lock` needs to be updated``, in CI | `pyproject.toml` changed without `uv.lock`: run `uv lock` and commit both files |
| a link reported by `make links`, or by the *Links* workflow | the page moved or closed: correct the address. A site that refuses automated requests goes in the `exclude` list of [`.lychee.toml`](.lychee.toml) |
| `error: Chrome or Chromium is needed to draw the social preview` | no browser was found: install one, or name its program: `CHROME=/path/to/chrome make social` |
| The Tab key inserts the wrong indentation | the editor does not read [`.editorconfig`](.editorconfig): in VS Code, install the EditorConfig extension ([Editor settings](#editor-settings)) |
| `ModuleNotFoundError: No module named 'hustleops'`, in a folder of iCloud Drive | macOS hides the files of `.venv` that iCloud syncs, and Python 3.13 and later skip a hidden `.pth` file, the one that makes `src/` importable: keep the environment [out of the sync](#rebuilding-the-environment) |
| `ModuleNotFoundError`, or import errors that make no sense | the environment is out of date or damaged: `uv sync`; if that is not enough, [rebuild it](#rebuilding-the-environment) |

### GitHub

| Symptom | Cause and fix |
| --- | --- |
| `git push` is refused: `GH013: Repository rule violations found for refs/heads/main` | `main` only changes through a pull request ([Branch and tag rules](#-branch-and-tag-rules)). `git switch -c <branch>` takes the commits along; push that branch and open the pull request |
| `git push` is refused, and the message names a secret with its `commit` and its `path` | push protection found a token or a key in the commits ([Security settings](#-security-settings)); nothing reached GitHub. Remove it from the file, then `git commit --amend --all` when it is in the last commit, and push again |
| A pull request waits on `CI`: "Expected — Waiting for status to be reported" | no job named `CI` reported: `ci.yml` did not run on the pull request (a `paths` filter under `pull_request`), or the job was renamed. `uv run pytest -k rulesets` names the problem |
| `make test` fails: `… is pinned to 'v8', not to a commit hash` | an action was added or updated by tag: write its commit hash and keep the version in a comment. `gh api repos/<owner>/<action>/commits/<tag> --jq .sha` gives the hash |
| A pull request cannot be merged: "This branch is out-of-date with the base branch" | `main` received a commit after the branch was created: `gh pr update-branch`, or the button **Update branch**, then wait for `CI` again. With several pull requests of Dependabot open, merge one, update the next, and so on |
| A pull request cannot be merged: "Commits must have verified signatures" | a commit of the branch is not signed, or GitHub does not know its key ([Signed commits](#signed-commits)): sign the commits again (`git rebase --exec 'git commit --amend --no-edit -S' main`, then `git push --force-with-lease`). "Squash and merge" does not help, the rule reads the commits of the branch; the owner can merge with the bypass |
| `make rulesets-check` prints lines that start with `<` or `>` | GitHub and a file of `.github/rulesets/` differ: `<` is what GitHub holds, `>` the file. `make rulesets` sends the files again |
| `make release-check` answers `✗ pyproject.toml or CHANGELOG.md has changes that are not committed` | the target reads the two files in the folder, and a tag names HEAD: the version it would accept is not in a commit yet. Commit them on the branch of the release, merge it, then run the target again on `main` |
| After a tag, **Publish the release** is skipped | a job of CI failed on the tagged commit, and nothing was published. The tag stays: correct `main` through a pull request and release the next patch version |
| **Publish the release** failed: the tag is on GitHub, without a release | after a network error, **Re-run failed jobs** is enough. A mistake in the workflow cannot be corrected for that tag, whose run reads the workflow of its own commit: release the next patch version |
| A shared link of the repository still shows the former preview | the site keeps its own copy for days; some offer a tool that reads the page again (the Post Inspector of LinkedIn, `@WebpageBot` on Telegram) |
| The link check no longer runs on Mondays | GitHub pauses a scheduled workflow after 60 days without activity in the repository: switch it on again in the **Actions** tab, or with `gh workflow enable links.yml` |

### Rebuilding the environment

`.venv/` holds nothing of yours: uv creates it again from `uv.lock`, with the same versions.

```bash
rm -rf .venv                                     # 1. delete the environment
uv sync                                          # 2. create it again from uv.lock
```

The hooks keep working: `make setup` installed them for `.venv/bin/python`, which `uv sync` puts back.

In a folder synced by a cloud service (iCloud Drive, Dropbox, OneDrive), the thousands of files of `.venv`
are synced too, and that can damage it. With iCloud Drive the damage has a name: macOS marks the synced
files as hidden, Python 3.13 and later skip a hidden `.pth` file, and the package installed from `src/` is
no longer found. A folder whose name ends in `.nosync` is not synced: keep the environment there and leave
a link named `.venv` beside it; uv, the hooks and every `make` command follow the link (`.gitignore` lists
both names).

```bash
rm -rf .venv                                     # 1. delete the environment iCloud synced
uv venv .venv.nosync                             # 2. create a new one in a folder iCloud leaves alone
ln -s .venv.nosync .venv                         # 3. leave a link to it under the usual name
uv sync                                          # 4. install the packages into it
```

With another service, keep the environment outside the synced folder: `uv venv ~/.venvs/job-search-agents`,
then `ln -s ~/.venvs/job-search-agents .venv`.
