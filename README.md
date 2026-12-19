<div align="center">

# 📡 HustleOps

**AI agents that run the job hunt like production ops.**

[![CI](https://github.com/DmytroPalahin/job-search-agents/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/DmytroPalahin/job-search-agents/actions/workflows/ci.yml)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![pre-commit](https://img.shields.io/badge/pre--commit-enabled-brightgreen?logo=pre-commit&logoColor=white)](https://pre-commit.com)
[![Conventional Commits](https://img.shields.io/badge/Conventional%20Commits-1.0.0-FE5196?logo=conventionalcommits&logoColor=white)](https://www.conventionalcommits.org)
[![Keep a Changelog](https://img.shields.io/badge/changelog-Keep%20a%20Changelog-E05735)](CHANGELOG.md)

[![uv](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json)](https://docs.astral.sh/uv/)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://docs.astral.sh/ruff/)
[![ty](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ty/main/assets/badge/v0.json)](https://docs.astral.sh/ty/)
[![Status: pre-alpha](https://img.shields.io/badge/status-pre--alpha-orange)](#-status-and-roadmap)

</div>

---

## 📖 Contents

1. [Why](#-why)
2. [How it works](#-how-it-works)
3. [Status and roadmap](#-status-and-roadmap)
4. [Quick start](#-quick-start)
5. [Configuration](#-configuration)
6. [Repository](#-repository)
7. [Documents](#-documents)
8. [The name](#-the-name)
9. [License](#-license)

## 🎯 Why

Looking for a job is an operations problem that people still run by hand:

- the same filters are replayed every morning on dozens of career sites and job boards;
- a posting published on the site of a company reaches an alert days later, or never;
- ten postings describe the same job in ten wordings, and none says plainly whether it fits;
- nothing remembers what was already read, skipped or applied to.

HustleOps runs it as a pipeline. It watches the sources, reads each new posting once, scores it against
one profile, says why, and sends the few that matter to a phone, where the decision is one tap away.

It is also a learning project built in the open: agents written from scratch, then evaluated, traced,
costed, deployed and operated like a production service, with every decision
[written down](docs/adr/README.md).

## 🔄 How it works

```mermaid
flowchart LR
    subgraph Sources
        ATS["applicant tracking systems<br/>with a public API"]
        BOARDS["job boards"]
        SITES["career sites<br/>of large companies"]
    end
    SCOUT(["scout agent<br/>finds how a site is read,<br/>writes its connector"])
    PROFILE[("profile<br/>private")]
    ATS --> COLLECT["collect<br/>no model: HTTP, JSON,<br/>a schedule"]
    BOARDS --> COLLECT
    SITES --> COLLECT
    SCOUT -. configures .-> COLLECT
    COLLECT --> EXTRACT["extract<br/>a model turns a posting<br/>into typed fields"]
    EXTRACT --> MATCH["match<br/>a score, its reasons,<br/>the deal-breakers"]
    PROFILE --> MATCH
    MATCH --> DELIVER["deliver<br/>a message with three buttons:<br/>interested, skip, applied"]
    DELIVER --> FEEDBACK["feedback<br/>the decisions, kept"]
    FEEDBACK -. evaluates .-> MATCH
```

1. **Collect.** Connectors read the postings of each source on a schedule, through the interface the
   source offers: a public API, a JSON address, a feed. No model is called here.
2. **Extract.** A model turns the free text of a new posting into typed fields: the stack, the seniority,
   the contract, the place and the share of remote work, the language, the salary when it is given.
3. **Match.** An agent compares the posting with the profile and answers with a score, the reasons for
   it and the deal-breakers it found.
4. **Deliver.** The postings above the bar arrive as a message, each with three buttons: interested,
   skip, applied.
5. **Feedback.** Every decision is kept. Together they are the set the agents are evaluated on, and an
   applied posting goes to the tracker of applications, so that nothing is sent twice.

A **scout agent** works beside the pipeline: given the career site of a company, it finds how the site
is read, writes the settings of its connector and checks that postings come out. It runs when a source
is added or stops answering, not on every collection.

The rules the design follows:

- **A model only where a rule cannot do the work.** Collection is plain code, which costs nothing to
  run and fails loudly. A model reads prose and weighs a fit.
- **Measured, not eyeballed.** An agent has an evaluation set, and a change that makes it worse fails.
- **A budget.** Every call of a model is counted, and a day has a ceiling it cannot pass.
- **Polite to its sources.** Only what a source lets a program read; no scraping of LinkedIn, and no
  application sent on its own: a person decides and applies.
- **Nothing private in the repository.** The profile, the list of companies, the applications and the
  tokens stay on the machine that runs the agents.

[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) describes each part.

## 🚧 Status and roadmap

> [!NOTE]
> The project is at its beginning. Its first step works: `hustleops collect` reads the companies of
> a watchlist at Greenhouse, Lever, Ashby, SmartRecruiters, Recruitee and Teamtailor, and keeps their
> postings and their history in PostgreSQL. The rest of the pipeline above is the design the roadmap builds, one milestone at a
> time.

| # | Milestone | What it brings | State |
| :---: | --- | --- | --- |
| 0 | Foundations | the repository: the package, the checks, CI/CD, the rules, the documents | done |
| 1 | Collect | connectors for the applicant tracking systems with a public API, PostgreSQL, `hustleops collect`; the first release, on PyPI | next |
| 2 | Extract | a posting as typed fields, with Claude behind a port; the cost and the trace of each call | planned |
| 3 | Match | the profile, and the matcher agent on a tool-use loop written by hand | planned |
| 4 | Deliver | the Telegram bot and its decisions; the Notion tracker, read and written | planned |
| 5 | Evaluate | an evaluation set made of past decisions, run in CI; a daily budget | planned |
| 6 | Scout | the scout agent and its MCP server; job boards and the career sites of large companies | planned |
| 7 | Operate | a server, Docker Compose, a deployment from CI, backups and alerts | planned |
| 8 | Compare | the same agents on LangGraph, on the same evaluation set: quality, cost, code | planned |
| 9 | Dashboard | a web page beside the bot | planned |

The [milestones](https://github.com/DmytroPalahin/job-search-agents/milestones) and their issues on
GitHub are the live version of this table; [CHANGELOG.md](CHANGELOG.md) lists what is done.

## ⚡ Quick start

Requirements: [uv](https://docs.astral.sh/uv/), Git and GNU Make; Docker for the database. uv installs
Python and every dependency.

```bash
git clone https://github.com/DmytroPalahin/job-search-agents.git
cd job-search-agents
make setup                                       # the Python environment and the Git hooks
uv run hustleops --version                       # the command line of the package
make db                                          # a PostgreSQL in Docker, with the schema of the package
make check                                       # what CI runs: the hooks, the commit messages, the tests
```

`make db` starts the database of [`compose.yaml`](compose.yaml) on `127.0.0.1:54320` and applies the
migrations; `make db-stop` stops it and keeps what it holds. A database of your own gets its schema from
`hustleops migrate`, which reads its address in `HUSTLEOPS_DATABASE_URL`:

```console
$ uv run --env-file .env hustleops migrate
applied 0001_companies_postings_and_runs
the schema is up to date: 1 of 1 migrations, 1 applied now
```

### Collect

Once the watchlist names the companies to follow and `.env` the database
([Configuration](#-configuration)), `hustleops collect` reads each company at its source and keeps its
postings. It prints one line per company: the postings it read, and how many of them are new, changed,
gone and back since the run before. Here, the first run of a watchlist of six companies, one at each
source:

```console
$ uv run --env-file .env hustleops collect
run 1, started 2026-12-18 08:00 UTC: 6 of 6 companies read

company           connector        read  new  changed  gone  back
Acme Robotics     greenhouse          2    2        0     0     0
Globex Analytics  lever               2    2        0     0     0
Initech Cloud     ashby               2    2        0     0     0
Hooli Freight     smartrecruiters     2    2        0     0     0
Vandelay Health   recruitee           2    2        0     0     0
Wonka Energy      teamtailor          2    2        0     0     0
total                                12   12        0     0     0
```

A company that cannot be read does not stop the others. It is reported with the name of the error and
its reason, and with how long it has lasted; what was kept of it is not touched:

```console
$ uv run --env-file .env hustleops collect
run 4, started 2026-12-21 08:00 UTC: 5 of 6 companies read

company           connector        read  new  changed  gone  back
Acme Robotics     greenhouse          2    0        0     0     0
Globex Analytics  lever            not read: SourceRefusedError: the source asks for a login or forbids (403)
                                   not read for 2 runs in a row, last read on 2026-12-19 08:00 UTC
Initech Cloud     ashby               2    0        0     0     0
Hooli Freight     smartrecruiters     2    0        0     0     0
Vandelay Health   recruitee           2    0        0     0     0
Wonka Energy      teamtailor          2    0        0     0     0
total                                10    0        0     0     0
```

- `--company NAME` reads one company of the watchlist, `--source CONNECTOR` the companies of one
  connector; both may be repeated.
- The exit code says how far the run went: `0` every company was read; `1` at least one was not, and
  the postings of the others are kept; `2` the run was asked wrong (a watchlist that is refused, an
  option that names nothing, no address of a database); `3` the database could not be used.
- A board that loses five postings or more at once, and half of what it showed, gets a `warning:` line:
  a source that changed can look like this. The run itself is kept in the database, with these figures.

The package is not on PyPI yet: it will be from the first release that collects postings.

## 🔐 Configuration

What the agents know about the person they work for is configuration, and none of it is in the
repository, which shows an invented example of each file:

| What | Where | The repository shows |
| --- | --- | --- |
| The watchlist: the companies to watch | `conf/local/watchlist.toml` | [`conf/example/watchlist.toml`](conf/example/watchlist.toml) |
| The profile: what is wanted, what is refused, the experience | `conf/local/profile.toml` | [`conf/example/profile.toml`](conf/example/profile.toml) |
| The tokens: the model provider, the bot, the tracker, the database | the environment | [`.env.example`](.env.example): the names of the variables |

```bash
cp conf/example/*.toml conf/local/               # then write yours: git leaves conf/local/ out
cp .env.example .env                             # then give a token its value: git leaves .env out
```

- A file that does not fit is refused with the line and the reason, for every mistake at once, those
  of its shape and those its connectors find:
  `conf/local/watchlist.toml:9: conector: this key is not known here`.
- A company of the watchlist names its connector and gives the settings that one asks for: the
  example shows them. Another name, or another setting, is refused the same way.

  | Connector | A company is found by |
  | --- | --- |
  | `greenhouse`, `ashby` | `board`: the last part of the address of its job board |
  | `lever` | `site`: the last part of the address of its job site; `instance = "eu"` for a company Lever hosts in Europe |
  | `smartrecruiters` | `company`: the last part of the address of its career page; `country = "fr"` to read the postings of one country only |
  | `recruitee`, `teamtailor` | `site`: the host of its career site, as `acme.recruitee.com` or `careers.acme.example` |

- SmartRecruiters answers a name it does not know as a company with no posting: a company that shows
  `0` there may be a name written wrong. It is also asked once per posting, at every run: `country`
  keeps a large company short.
- Recruitee asks for a token of the company from 10 February 2027: a company read there is reported as
  refused from that day on.
- `HUSTLEOPS_CONFIG_DIR` names another folder than `conf/local` for the two files.
- A token is never printed, and the package reads no `.env` by itself: `uv run --env-file .env hustleops`
  gives it its environment.
- `HUSTLEOPS_DATABASE_URL` is the address of the database, written
  `postgresql://<user>:<password>@<host>:<port>/<database>`; no message shows its password.
- `hustleops collect` reads the watchlist. The profile is read by the step that matches, which is to
  come.

## 📁 Repository

```text
.
├── src/hustleops/     the package, and its command line
├── conf/              an invented watchlist and profile; yours go in conf/local/, which git leaves out
├── tools/             the checks the repository wrote for itself: changelog, commit messages
├── tests/             the tests of the package, the tools, the workflows, the rules and the documents
├── docs/              the architecture, and one record per decision
├── social-preview/    the image a shared link shows: its page, and one PNG per theme
├── .github/           workflows, rulesets, Dependabot, issue forms, pull request template
├── compose.yaml       the PostgreSQL of a developer: make db
└── Makefile           one command per task: make help
```

## 📚 Documents

| Document | What it holds |
| --- | --- |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | the goals, the pipeline, the agents, the data, the quality gates, CI/CD |
| [docs/adr/](docs/adr/README.md) | the decisions, one record each: what was chosen, against what, at which cost |
| [CONTRIBUTING.md](CONTRIBUTING.md) | the manual of the repository: setup, checks, rules, commits, releases, troubleshooting |
| [CHANGELOG.md](CHANGELOG.md) | what changed, version by version |
| [SECURITY.md](SECURITY.md) | how to report a weakness, and how the repository is protected |
| [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) | how to behave |

## 🧠 The name

**Hustle** is the job hunt as it is: daily legwork that rewards whoever shows up first. **Ops** is how it
is run here, in the sense of DevOps and MLOps: automated, observable, measured, and on call so that a
person does not have to be.

## 📜 License

[Apache License 2.0](LICENSE). Copyright 2026 Dmytro Palahin.
