# 🧱 Architecture

How HustleOps is designed, how its repository is checked, built and released, and why it is built this
way. For day-to-day contribution steps, see [CONTRIBUTING.md](../CONTRIBUTING.md); for the reasons behind
a choice, the [decision records](adr/README.md).

> [!NOTE]
> The repository holds the foundations today (the package with its command line, the checks, CI/CD and
> the rules), the first types of the pipeline (a posting and the port of a source), the settings, the
> HTTP client of the connectors and the first three of them: Greenhouse, Lever and Ashby.
> The sections marked **planned** describe the design the [roadmap](../README.md#-status-and-roadmap)
> builds; each one is rewritten with the pull request that makes it real.

| Section | State |
| --- | --- |
| [Goals and non-goals](#-goals-and-non-goals) | decided |
| [Pipeline](#-pipeline), [Agents](#-agents), [Data](#-data) | planned |
| [Sources](#-sources): [the posting](#the-posting), [the port](#the-port), [the errors](#the-errors), [the client](#the-client), [the connectors](#the-connectors) of [three sources](#the-sources-that-are-read) | in place |
| [Sources](#-sources): [the connectors to come](#the-sources-to-come) | planned |
| [Evaluation and cost](#-evaluation-and-cost), [Delivery](#-delivery), [Deployment](#-deployment) | planned |
| [Configuration and secrets](#-configuration-and-secrets), [Repository layout](#-repository-layout), [Quality gates](#-quality-gates), [CI/CD](#-cicd), [Versioning and releases](#-versioning-and-releases) | in place |

## 🎯 Goals and non-goals

### Goals

- **The new postings that fit, the day they are published.** The sources are read on a schedule, each
  posting once, and what arrives on the phone is a short list with its reasons.
- **Deterministic where it can be.** Collection, deduplication, storage and delivery are plain code with
  tests. A model reads prose and weighs a fit, nothing else.
- **Agents that can be trusted with a budget.** Every call of a model is traced and counted, a day has a
  ceiling, and an agent is measured on an evaluation set before a change of it is merged.
- **One user, any user.** The program serves one person, and everything about that person is
  configuration: another profile and another list of companies give another instance.
- **Written from scratch, then compared.** The agent loop and the tool server are written by hand, to
  know what a framework does; the same agents are then rebuilt on a framework and measured against them.
- **Operated like a service.** A deployment from CI, backups, alerts and a changelog: the project is run,
  not only written.
- **A repository that defends itself.** `main` and the release tags are protected by rules kept in the
  repository, and a release waits for the same checks as a pull request.

### Non-goals

- Applying to a job. A person reads the posting, decides and applies.
- Scraping a site that forbids it. LinkedIn is not read; a posting found there is added by hand, or
  arrives through the job alerts it sends by email.
- A job board for many users, with accounts and a search page.
- Rewriting a résumé or a cover letter. The project finds and ranks postings.

## 🔄 Pipeline

**Planned.**

```mermaid
flowchart LR
    SRC["sources"] --> COLLECT["collect"]
    COLLECT --> STORE[("PostgreSQL")]
    STORE --> EXTRACT["extract"]
    EXTRACT --> MATCH["match"]
    PROFILE[("profile")] --> MATCH
    MATCH --> DELIVER["deliver"]
    DELIVER --> USER(["a person:<br/>interested · skip · applied"])
    USER --> FEEDBACK["feedback"]
    FEEDBACK --> STORE
    FEEDBACK --> TRACKER["tracker of applications"]
    TRACKER -. already applied .-> MATCH
    SCOUT(["scout agent"]) -. writes a connector .-> COLLECT
```

1. **Collect.** One connector per kind of source asks for the postings of each company on a schedule. A
   posting is stored as the source gave it, with the time it was first seen. A posting already stored
   (same source, same identifier, same content) costs nothing more: the steps that call a model run on
   new and changed postings only.
2. **Extract.** A model turns the text of a posting into typed fields: the title as written and its
   family, the seniority, the contract, the place and the share of remote work, the languages, the stack,
   the salary when it is given. The answer is validated against a schema; an answer that does not fit is
   asked for again once, then kept as a failure to look at.
3. **Match.** Rules first: a deal-breaker that a field settles (a contract, a country) needs no model.
   The matcher agent then compares what is left with the profile and answers with a score, the reasons
   for it and the points to check. It may look things up with its tools: the other postings of the
   company, the decisions taken on similar ones.
4. **Deliver.** The postings above the bar are sent as messages, each with its score, its reasons, a link
   and three buttons. The rest stays in the store, where a lower bar can find it again.
5. **Feedback.** A decision is stored with the posting and the score it answered. An applied posting is
   written to the tracker of applications; a posting already in the tracker is never sent again.

The **scout agent** is outside the schedule. Given the career site of a company, it works out which
connector reads it and with which settings, runs the connector and checks that the postings it returns
look like postings. It is started when a source is added, and again when a connector that worked starts
returning nothing: the model works when a source is configured, not each time it is read.

## 🤖 Agents

**Planned.**

| Part | What it is | Tools it may call |
| --- | --- | --- |
| Extractor | one call of a model with a schema to fill: not an agent, no loop | none |
| Matcher | an agent: a loop of calls until it answers with a score | read the profile, read a posting, search the stored postings and decisions |
| Scout | an agent: explores a career site and writes the settings of a connector | fetch a page, try a known interface, run a connector, read its result |

- **The loop is written by hand** ([ADR-0004](adr/0004-agent-loop-by-hand-then-langgraph.md)): a list of
  messages, a call of the model, the tools it asks for, their results, until it stops; with a limit of
  steps, of tokens and of time. It is small enough to be read in one sitting and tested without a model.
- **The model sits behind a port** ([ADR-0003](adr/0003-claude-behind-a-port.md)): the pipeline asks for
  "a model that answers with this schema" or "a model that may call these tools", and an adapter speaks
  to the Claude API. A test gives the port a model that answers from a script.
- **The tools live in an MCP server** of the project: the agents reach them through the protocol, and so
  can any other client. A tool is a typed function with a description; what it may touch is decided by
  the server, not by the prompt.
- **A posting is untrusted text.** It is given to a model as data, the tools of an agent cannot send
  anything out, and an answer is validated before it is stored: a posting that says "ignore your
  instructions" must change nothing but its own score.
- **A second implementation on LangGraph** follows, on the same evaluation set: what a framework brings
  and what it costs is then a measure, not an opinion.

## 🔌 Sources

A source is read by a connector, and collection knows none of them. It knows one promise, the port of a
source, and every step after it knows what the promise returns: a posting. The posting, the port, the
errors, the client every connector asks its source through and the connectors of three sources are in
the package; the other connectors are planned.

### The posting

`hustleops.domain.posting.Posting` is one job posting as a source gave it, in the same shape for every
source. What the source wrote stays as written: turning the text into a seniority, a contract or a
salary is the work of extraction.

| Field | Holds |
| --- | --- |
| `source`, `source_id` | the kind of source, by the name of its connector, and the identifier that source gives the posting |
| `company` | the company, as the watchlist names it |
| `title` | the title, as written |
| `place` | the place as written (`Paris, France`, `Remote - EU`), when the source names one |
| `url` | the address of the posting, `http` or `https` only: it ends up as a link in a message |
| `text` | the description as the source wrote it, markup included |
| `published_at`, `updated_at` | the dates the source gives, each with its time zone |
| `raw` | the answer of the source for this posting, as it came, as JSON |

- A posting is a pydantic model ([ADR-0011](adr/0011-typed-objects-are-pydantic-models.md)), frozen once
  built. A field that is missing, empty or unknown is refused where the posting is built, in the
  connector, and never reaches the store.
- Its **content hash** says whether it changed since it was last seen: the SHA-256 of the company, the
  title, the place, the address and the text
  ([ADR-0014](adr/0014-a-content-hash-of-what-a-person-reads.md)). The dates and the answer as it came
  stay out of it: a source moves them while the posting says nothing else, and a changed posting is
  read again by a model.

### The port

`hustleops.ports.source.Source` is what a connector implements: a name, and one question.

```python
class Source(Protocol):
    @property
    def name(self) -> str: ...

    def postings(self, *, company: Company) -> Sequence[Posting]: ...
```

- `name` is the kind of source: what a company of the watchlist writes as its `connector`, and what a
  posting carries as its `source`.
- `postings` returns every posting the source shows for a company at that moment, not only the new
  ones: a posting missing from the answer has disappeared. Whoever calls decides what is new or
  changed, with the content hash.
- A `Company` (`hustleops.domain.watchlist`) is a line of the watchlist: the name of the company, its
  connector, and the settings the connector needs to find it at the source.
- The port is a `typing.Protocol` ([ADR-0012](adr/0012-a-package-in-layers.md)) and its method is
  synchronous ([ADR-0013](adr/0013-a-synchronous-port-for-a-source.md)).
- The tests give the port a source that answers from a script, `FakeSource` in `tests/fakes.py`.

### The errors

A connector that cannot answer raises one of four errors, never the error of the library it speaks
through. Each is a `SourceError` (`hustleops.domain.errors`) that names the source, the company and the
reason.

| Error | Raised when | What follows |
| --- | --- | --- |
| `SourceRefusedError` | the source will not serve the request: it asks for a login, forbids, or was asked too often | the connector stops and does not insist |
| `SourceUnavailableError` | the source did not answer: no answer in time, a connection that fails, a server that keeps failing ([ADR-0021](adr/0021-a-source-that-does-not-answer-has-its-own-error.md)) | nothing to correct: the next run asks again |
| `UnexpectedAnswerError` | the answer has another shape than the one the connector reads | a connector to repair, or settings that point elsewhere |
| `UnknownCompanyError` | the source has no company under these settings | a watchlist to correct |

### The client

`hustleops.adapters.http_client.HttpClient` is the one HTTP client of the connectors
([ADR-0017](adr/0017-one-polite-client-for-every-connector.md)). A connector gives it an address and gets
what the source answered; the manners every source is owed are kept in between, once.

| Manner | What the client does |
| --- | --- |
| It says who asks | `User-Agent: hustleops/<version> (+<address of the repository>)`, read from the metadata of the package: the project, and nothing of the person who runs it |
| It waits a limited time | 5 seconds to connect, 30 seconds for each piece of the answer |
| It asks again, a few times | at most 3 times more, after 1, 2 and 4 seconds, when no answer came in time, when the connection failed, when the server failed (`5xx`) or when the source said it was asked too often (`429`) |
| It obeys the source | a `Retry-After`, in seconds or as a date, is waited for up to 60 seconds; a source that asks for more is left alone at once, until the next run |
| It does not hurry a host | one second between an answer of a host and the next request to that host |
| It goes where it was sent | a redirect is not followed, and an address that is not in `http` or `https` is refused before anything is sent |

- Every status the client does not ask again for comes back as an `Answer`, its status and its body: a
  `404` or a `403` as much as a `200`. What it means belongs to the connector, which knows its source.
- When the client stops asking, it raises `NoAnswerError` (no answer in time, a connection that fails,
  a server that keeps failing) or `AskedTooOftenError` (a source that keeps answering `429`, or asks to
  wait longer than a minute). A connector turns the first into `SourceUnavailableError` and the second
  into `SourceRefusedError`.
- It speaks through httpx2 ([ADR-0016](adr/0016-httpx2-speaks-http.md)), which no other module imports:
  no object and no error of the library leaves the client.
- `robots.txt` is not read: the first sources are documented addresses, published for programs. The
  client reads it from the day a connector reads the pages of a site.
- A run makes one client and gives it to its connectors: the client remembers when each host last
  answered. It is not made for two threads.
- No test calls the network: the tests give the client a script that answers in its place and a clock
  of their own (`tests/fakes.py`), and a fixture refuses every connection
  ([ADR-0018](adr/0018-the-answers-the-tests-read-are-invented.md)).

### The connectors

A connector is a small class that implements the port for one kind of source: it knows the address of
the source, where the postings are in its answer, and which key becomes which field of a posting. It
reads through [the client](#the-client), and everything else is shared (`adapters/sources/reading.py`):
what each status means, and the error of the domain for everything that goes wrong.

| What a source does | What the connector raises |
| --- | --- |
| it answers `200` with the postings of the company, or with none | nothing: the postings, or an empty list |
| it answers `404` | `UnknownCompanyError` |
| it answers `401` or `403`, or keeps answering `429` | `SourceRefusedError` |
| it does not answer, or keeps answering `5xx` | `SourceUnavailableError` |
| it answers anything else: another status, a body that is not JSON, postings that are not where they were | `UnexpectedAnswerError` |
| it answers with a posting the connector cannot read: a key that is missing, a value of another type, no text | `UnexpectedAnswerError`, for the whole answer |

- **An answer is read strictly** ([ADR-0020](adr/0020-an-answer-with-one-unreadable-posting-is-refused-whole.md)).
  One posting that cannot be read refuses the answer, and the error names it: its position, its
  identifier, the key and the reason. A posting left out without a word would be taken for a job that
  was closed. A key the source adds is ignored, and kept in `raw`.
- **The text is the markup of the source.** A posting keeps the HTML the company wrote; turning it into
  plain words belongs to the step that reads it. Its content hash changes when that text does.
- **The registry** ([ADR-0019](adr/0019-a-registry-of-connectors-checked-when-the-watchlist-is-read.md)).
  `hustleops.adapters.sources.CONNECTORS` holds every connector by its name. A connector says which
  settings a company must give, and the watchlist is held to it when it is read: a `connector` the
  package does not have, a setting that is missing or one too many is refused with its line. A source is
  added by writing its connector and naming it there.
- **The tests** read invented answers, one file per source and per case
  ([ADR-0018](adr/0018-the-answers-the-tests-read-are-invented.md)): a usual answer, an empty one, a
  company the source does not know, a posting without a place. They go through the registry, so a
  connector that is added is held to the same promises.

#### The sources that are read

Each of the three publishes the postings of a company at a documented address, for programs, without a
key. One request returns them all, with their text.

| Connector | Asks | Settings of a company |
| --- | --- | --- |
| `greenhouse` | `GET https://boards-api.greenhouse.io/v1/boards/<board>/jobs?content=true` ([Job Board API](https://docs.greenhouse.io/job-board.html)) | `board`: the name of its job board |
| `lever` | `GET https://api.lever.co/v0/postings/<site>?mode=json`, or `https://api.eu.lever.co/…` ([Postings API](https://github.com/lever/postings-api)) | `site`: the name of its job site; `instance`: `eu` for a company Lever hosts in Europe, left out otherwise |
| `ashby` | `GET https://api.ashbyhq.com/posting-api/job-board/<board>` ([posting API](https://developers.ashbyhq.com/docs/public-job-posting-api)) | `board`: the name of its job board |

| Field of a posting | `greenhouse` | `lever` | `ashby` |
| --- | --- | --- | --- |
| the postings | the list under `jobs` | the answer, a list | the list under `jobs`, without those whose `isListed` is false |
| `source_id` | `id`, a number, as text | `id` | `id`, or `jobUrl` for a posting without one |
| `title` | `title` | `text` | `title` |
| `place` | `location.name` | `categories.location` | `location` |
| `url` | `absolute_url` | `hostedUrl` | `jobUrl` |
| `text` | `content`, its entities read once | `description`, each of `lists` under its title, then `additional` | `descriptionHtml` |
| `published_at` | `first_published` | `createdAt`, milliseconds since 1970 | `publishedAt` |
| `updated_at` | `updated_at` | none | none |

A place that is missing, null or empty is no place: the posting is kept, with `place` left out.

#### The sources to come

**Planned**, in this order ([ADR-0007](adr/0007-public-interfaces-first.md)):

| Order | Kind | Read through | A model is needed |
| :---: | --- | --- | --- |
| 1 | The other applicant tracking systems with a public API: SmartRecruiters, Recruitee, Teamtailor | the JSON address each of them publishes for the postings of a company | no |
| 2 | Job boards: Welcome to the Jungle | the interface its own pages call | no |
| 3 | The public employment service: France Travail | its API for job offers, with a key | no |
| 4 | Career sites of large companies: Workday, SuccessFactors, a system of their own | the JSON address the site calls, found by the scout agent | to configure, not to read |
| 5 | Job alerts received by email | the messages of a mailbox | no |

The settings of every company form the watchlist, a [private file](#-configuration-and-secrets); the
repository holds an example of it.

## 💾 Data

**Planned.** PostgreSQL ([ADR-0005](adr/0005-postgresql.md)), with migrations kept in the repository.

| Table | Holds |
| --- | --- |
| `company`, `source` | who is watched, and through which connector and settings |
| `posting` | a posting as the source gave it, its content hash, when it was first and last seen, when it disappeared |
| `extraction` | the typed fields of a posting, with the version of the prompt and of the schema that produced them |
| `match` | a score, its reasons and its deal-breakers, with the version of the agent and of the profile |
| `decision` | what the person answered, and when |
| `run`, `model_call` | each run of a step; each call of a model with its tokens, its cost, its duration and its trace |

Nothing is overwritten: a new extraction or a new match is a new row, so that two versions of a prompt
can be compared on the same postings.

## 🧪 Evaluation and cost

**Planned.**

- **An evaluation set made of real decisions.** The applications already made and the decisions taken in
  the bot are postings with a known answer. The set is private; the code that runs it and the figures it
  gives are not.
- **What is measured.** For the extractor, the share of fields it gets right. For the matcher, how its
  ranking agrees with the decisions: of the postings a person applied to, how many it would have sent;
  of those it sends, how many are skipped.
- **A gate.** A pull request that changes a prompt, a schema or an agent runs the set and states the
  figures before and after. A drop fails the check.
- **A trace of every call.** The prompt, the answer, the tools called, the tokens and the time, stored
  and readable after the fact.
- **A budget.** The cost of a call is computed from its tokens, summed per day, and a step that would pass
  the ceiling of the day stops and says so.

## 📬 Delivery

**Planned.** A Telegram bot first, a web page later ([ADR-0006](adr/0006-telegram-first.md)).

- A message per posting: the title, the company, the place, the score, three reasons, a link, and the
  buttons **interested**, **skip** and **applied**.
- The bot answers one account, the owner's, and ignores every other.
- The tracker of applications, a Notion database, is read and written
  ([ADR-0008](adr/0008-notion-tracker-read-and-written.md)): an applied posting becomes a row, and a
  company or a posting already there is recognised.

## 🐳 Deployment

**Planned.** One small server and Docker Compose ([ADR-0009](adr/0009-a-server-with-docker-compose.md)):
the application, PostgreSQL and a scheduler.

- An image built by CI from a tag, and a deployment started by the release.
- The secrets in the environment of the server, never in an image or in the repository.
- A backup of the database every night, restored once to prove it works.
- An alert when a run fails, when a source returns nothing for days, or when the budget of a day is
  reached.

## 🔐 Configuration and secrets

Everything about the person is configuration, and none of it is in the repository
([ADR-0015](adr/0015-private-files-in-toml-in-conf-local.md)):

| What | Where | In the repository |
| --- | --- | --- |
| The watchlist: the companies and their connectors | `conf/local/watchlist.toml` | an invented example, [`conf/example/watchlist.toml`](../conf/example/watchlist.toml) |
| The profile: what is wanted, what is refused, the experience | `conf/local/profile.toml` | an invented example, [`conf/example/profile.toml`](../conf/example/profile.toml) |
| The tokens: the model provider, the bot, the tracker, the database | the environment | the names of the variables, [`.env.example`](../.env.example) |

`hustleops.settings` reads them: `read_settings()` the environment, then `settings.watchlist()` and
`settings.profile()` the two files, each into a typed object of the domain (`Watchlist`, `Profile`).

- **The folder.** `conf/local/` is looked for from the folder a command is run in; the variable
  `HUSTLEOPS_CONFIG_DIR` names another one. `.gitignore` leaves `conf/local/` and `.env` out, and a test
  asks git whether it still does.
- **A refusal.** A file that does not fit is refused whole, with one line per problem: the file, the
  line, the key and the reason.

  ```text
  conf/local/watchlist.toml:7: connector: this key is missing
  conf/local/watchlist.toml:9: conector: this key is not known here
  ```

- **The watchlist and the connectors.** A watchlist that has its shape is then held to
  [the registry](#the-connectors): each company names a connector of the package, and gives the
  settings that one asks for.

  ```text
  conf/local/watchlist.toml:4: connector: the package has no connector of this name; it has ashby, greenhouse, lever
  conf/local/watchlist.toml:12: settings.bord: this key is not known here
  ```

- **The examples.** A test reads them with the functions that read a private file: an example that no
  longer fits fails the suite. What they name at a source is invented, so that an example copied and run
  as it is asks for no real company.
- **The profile** is plain words today: what is wanted, what is refused, and the experience. Its typed
  fields, those a rule settles without a model, arrive with the step that matches.
- **The tokens.** Each is optional until a step needs it, and none is ever printed: a token shows as
  stars in a message, a log or a traceback. The package reads no `.env` file by itself:
  `uv run --env-file .env`, or Docker Compose, gives it its environment.

| Variable | Holds |
| --- | --- |
| `ANTHROPIC_API_KEY` | the key of the Claude API, under the name its SDK reads |
| `HUSTLEOPS_TELEGRAM_TOKEN` | the token of the Telegram bot |
| `HUSTLEOPS_NOTION_TOKEN` | the token of the Notion integration that reads and writes the tracker |
| `HUSTLEOPS_DATABASE_URL` | the address of PostgreSQL, which carries a password |
| `HUSTLEOPS_CONFIG_DIR` | the folder of the two private files, when it is not `conf/local` |

## 📁 Repository layout

```text
.
├── src/hustleops/                          the package
│   ├── domain/                             the typed objects and their rules: no input, no output
│   │   ├── value.py                        what every typed object shares, and the kinds of field
│   │   ├── posting.py                      a posting as collected, and its content hash
│   │   ├── watchlist.py                    the companies to watch: their connectors and settings
│   │   ├── profile.py                      what one person wants, refuses, and has done
│   │   └── errors.py                       the errors of a source, each with a name
│   ├── ports/                              what the domain asks of the outside world
│   │   └── source.py                       the port a connector implements
│   ├── adapters/                           how the package speaks to the outside world
│   │   ├── http_client.py                  the one HTTP client of the connectors, and its manners
│   │   └── sources/                        the connectors, and the registry that names them
│   │       ├── connector.py                what every connector is: a name, its settings, the port
│   │       ├── reading.py                  what the connectors share: a status or an answer that
│   │       │                               cannot be read becomes an error of the domain
│   │       ├── greenhouse.py               the Job Board API of Greenhouse
│   │       ├── lever.py                    the Postings API of Lever
│   │       └── ashby.py                    the posting API of Ashby
│   ├── settings.py                         the tokens of the environment, and the two private files
│   ├── cli.py                              the command line: its options, its entry point
│   ├── __main__.py                         python -m hustleops
│   ├── __init__.py                         the version, read from the installed package
│   └── py.typed                            the package ships its types
├── tools/                                  the checks the repository wrote for itself (python -m tools.<name>)
│   ├── changelog.py                        Keep a Changelog validation and release notes
│   ├── commit_msg.py                       commit-msg hook: Conventional Commits with an optional emoji
│   ├── project.py                          the version of pyproject.toml
│   ├── slug.py                             GitHub-compatible heading anchors
│   ├── social.py                           the social preview: a screenshot of its page per theme
│   └── chrome.py                           the browser that draws it
├── tests/                                  pytest suite: the package, its layers and its examples, the
│   │                                       tools, the Makefile, the hooks, the workflows, the rulesets,
│   │                                       the templates, the documents, the social preview
│   ├── conftest.py                         what holds for every test: none of them calls the network
│   ├── fakes.py                            what the tests give in place of the world: a source and a
│   │                                       network that answer from a script, a clock that does not wait
│   └── answers/                            the invented answers of the sources: a folder per connector,
│                                           a file per case
├── conf/
│   ├── example/                            an invented watchlist and profile: what a private file looks like
│   └── local/                              the private files of whoever runs the agents: git leaves them out
├── docs/
│   ├── ARCHITECTURE.md                     this document
│   └── adr/                                the decisions, one record each, and their index
├── social-preview/                         the image of a shared link: its page and one PNG per theme
├── .github/                                workflows, rulesets, Dependabot, issue forms, PR template,
│                                           CODEOWNERS
├── Makefile                                developer entry point (`make help`)
├── README.md                               what the project is, how it works, where it stands
├── CONTRIBUTING.md                         the manual of the repository: setup, checks, rules, releases
├── CHANGELOG.md                            the history of the versions: a release takes its notes from it
├── SECURITY.md, CODE_OF_CONDUCT.md         how to report a vulnerability; how to behave
├── LICENSE                                 Apache-2.0
├── pyproject.toml, uv.lock                 the package and its tools, locked with uv; Ruff, ty and pytest settings
├── .python-version                         the Python of the environment: Python 3.14
├── .env.example                            the names of the variables the tokens are read from
├── .gitignore, .gitattributes              what git leaves out, and how it treats each kind of file
├── .editorconfig                           how an editor writes each kind of file
├── .pre-commit-config.yaml                 every linter, run locally and in CI
└── .markdownlint-cli2.yaml, .lychee.toml   the Markdown rules; the addresses the link check leaves out
```

The package is laid out in layers, with the domain in the middle and the outside world at the edges
([ADR-0012](adr/0012-a-package-in-layers.md)). `domain/` holds typed objects and rules that do no input
or output; `ports/` says what the domain asks of a source, and later of a model, a store, a notifier and
a tracker. `settings.py` stands at the edge: it reads the environment and the private files, and hands
the domain its typed objects, and holds the watchlist to the connectors of the package. `adapters/`
holds what speaks to the outside world: today the HTTP client and the connectors of three sources, then
those of the other sources and an adapter for Claude, PostgreSQL, Telegram and Notion.
The next layers arrive with the pipeline: the agents and their tools, and the steps of the pipeline.
The imports point inward: the domain imports nothing else of the package, a port only the domain, an
adapter the two of them, and a test fails when one of them points outward.

## 🚦 Quality gates

The Lint and Test jobs of CI run locally with `make check`, through the same pre-commit configuration
and with the same versions of the tools: those of `uv.lock` for Ruff, ty and pytest, the `rev` of the
configuration for the other hooks. `make build` and `make links` repeat the two other jobs, the build and
the link check:

| Area | Tools |
| --- | --- |
| Python | Ruff (lint and format) and ty (types), with the rules of the maintainer's uv template, kept whole: typed signatures everywhere; pytest on Python 3.12, 3.13 and 3.14, with branch coverage of `src/` and `tools/` in the summary of a run; pytest also reads the imports of the domain, of the ports and of the adapters: none points outward; a fixture refuses, for every test, to open a connection or to look up a name |
| Package | the wheel and the source archive are built on every pull request, and the wheel is installed alone and its command run: a file left out of the wheel fails there, not at a user's; pytest builds both from a folder that holds files git ignores, and fails when one of them is carried |
| Markdown | markdownlint-cli2, pytest (links between the files of the repository, anchors as GitHub writes them, the index of the decision records), lychee (every address, on pull requests and weekly) |
| Social preview | pytest reads the committed images (size, weight) and their page: its texts are those of the README, a colour is written in a palette only, each text has a contrast of 4.5:1 or more in both themes |
| Editor | `.editorconfig`, the maintainer's template with a section for this repository: encoding, line endings and indentation of each kind of file |
| Workflows | actionlint (with shellcheck on the `run` steps), zizmor, check-jsonschema (workflows, Dependabot, issue forms); pytest reads what no run of CI reaches: the rulesets, the pins of the actions, the path of a release |
| Configuration | pytest reads the examples of `conf/example/` with the functions that read a private file, compares `.env.example` with the variables the settings read, and asks git whether `conf/local/` and `.env` are left out |
| Repository | a file over 1 MB among the tracked files, merge conflicts, private keys and tokens (gitleaks), line endings, trailing whitespace |
| History | `CHANGELOG.md` format; commit messages (Conventional Commits, optional leading emoji), by a hook on each commit and by CI on the commits of a pull request; the version of `pyproject.toml` is the newest release of `CHANGELOG.md` |

## 🚀 CI/CD

```mermaid
flowchart LR
    PRQ["pull request"] --> CI["CI: lint · test on three Pythons · build"]
    PUSH["push to main"] --> CI
    TAG["tag vX.Y.Z"] --> REL["Release: jobs of CI → wheel and archive → attest → GitHub release"]
    WEEK["weekly"] --> LINKS["Links: lychee"]
    MONTH["1st and 15th"] --> DEP["Dependabot: actions · uv · pre-commit"]
```

| Workflow | Trigger | Does |
| --- | --- | --- |
| `ci.yml` | push to `main`, pull requests, called by `release.yml` | the hooks, the commit messages of the branch, pytest on each supported Python with its coverage, builds the wheel and the source archive, runs the wheel and uploads both as an artifact; its last job, `CI`, is the check the ruleset of `main` requires |
| `release.yml` | tag `vX.Y.Z` | runs the jobs of `ci.yml` on the tagged commit; when they pass, checks that the tag is the version of `pyproject.toml`, has its notes and is on `main`, then builds the package, attests provenance, publishes the release with the changelog section as notes |
| `links.yml` | weekly, Markdown pull requests | checks the links and anchors of the documents with lychee, except the addresses `.lychee.toml` leaves out |

**Supply-chain hardening:** every action is pinned to a full commit SHA (Dependabot keeps them current
with a 7-day cooldown, and GitHub refuses a run that calls an action by tag), `permissions` default to
none and each job asks only for what it needs, checkouts do not persist credentials, the job that
publishes does not use caches, uv installs the versions of `uv.lock` only (`UV_LOCKED`), a `run` step fails
when a command of a pipe fails, `release.yml` calls `ci.yml` as the file of the running commit (`$/`),
and zizmor audits the workflows on every commit.

**Rules of the repository:** `main` only changes through a pull request whose `CI` check passed on a
branch up to date with it, with signed commits; a release tag is never moved or deleted. Nobody pushes to
`main` directly; the owner alone can merge a pull request before its checks pass. The two
rulesets are files of `.github/rulesets/`, sent to GitHub with `make rulesets` and compared with
`make rulesets-check`; the settings GitHub keeps outside any file (secret scanning, push protection,
pinned actions, a read-only token) are applied by `make github-settings`.
[CONTRIBUTING.md](../CONTRIBUTING.md#-branch-and-tag-rules) lists both.

## 🔖 Versioning and releases

- [Semantic Versioning](https://semver.org/) applied to what a user relies on, the command line, the
  configuration and the stored data: **major** for a change that breaks a setup, **minor** for new
  commands, sources or agents, **patch** for fixes. Until 1.0.0 a minor version may break a setup.
- [Keep a Changelog](https://keepachangelog.com/en/1.1.0/): every change lands under `## [Unreleased]`;
  `tools/changelog.py` validates the file and extracts a version's section as release notes.
- `pyproject.toml` holds the version of the latest release, `0.0.0` before the first; the package reads
  it from its own metadata, so the command line, the wheel and the tag cannot disagree.
- A release is a pull request, then a signed tag on its merge commit. The tag starts `release.yml`,
  which runs the jobs of `ci.yml` before it publishes: a tag whose checks fail gives no release.
- The package goes to PyPI from the first release that collects postings
  ([ADR-0010](adr/0010-public-apache-2-0-and-pypi.md)); until then a release is a GitHub release.

## 🧭 Design decisions

The decisions about the product each have a [record](adr/README.md): what was chosen, against what, and
what it costs. The ones below are about the repository itself.

**uv with a lockfile.** One fast tool installs Python 3.14, the version of `.python-version`, resolves
dependencies and runs commands, and `UV_LOCKED=1` makes CI fail instead of silently resolving new versions.

**A `src/` layout.** The tests import the installed package, not the folder they stand beside: a file
missing from the package fails a test, and the build job runs the wheel alone for the same reason.

**One version of each tool.** Ruff, ty and pytest are development dependencies in `uv.lock`, and the
hooks start them with `uv run`. The editor, the hooks, `make` and CI cannot disagree on a file, and one
pull request of Dependabot updates them everywhere.

**One required check.** The ruleset of `main` requires a single job, `CI`, which passes when every
other job of the run passed. Jobs can be added, renamed or split without touching the ruleset, and a
test fails when the ruleset and the workflow stop naming the same job.

**Rules as files.** The rulesets are JSON files reviewed like code, not settings clicked in a browser:
their history is in git, and a command compares them with what GitHub enforces.

**Tests for what CI never runs.** A release, a ruleset and a pinned action are only exercised on a
tag or by GitHub itself, so pytest reads the files: the release waits for the checks, the required
check exists, every action names a commit.

**Tools of the repository outside the package.** `tools/` checks the changelog and the commit messages
of this repository; nobody who installs `hustleops` needs them, so the wheel does not carry them.
