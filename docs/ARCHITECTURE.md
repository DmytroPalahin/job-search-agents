# 🧱 Architecture

How HustleOps is designed, how its repository is checked, built and released, and why it is built this
way. For day-to-day contribution steps, see [CONTRIBUTING.md](../CONTRIBUTING.md); for the reasons behind
a choice, the [decision records](adr/README.md).

> [!NOTE]
> The repository holds the foundations today (the package with its command line, the checks, CI/CD and
> the rules), the first types of the pipeline (a posting and the port of a source), the settings, the
> HTTP client of the connectors and six of them, for Greenhouse, Lever, Ashby, SmartRecruiters,
> Recruitee and Teamtailor, the store that keeps the postings and their history in PostgreSQL, and the
> first step of the pipeline: `hustleops collect`.
> The sections marked **planned** describe the design the [roadmap](../README.md#-status-and-roadmap)
> builds; each one is rewritten with the pull request that makes it real.

| Section | State |
| --- | --- |
| [Goals and non-goals](#-goals-and-non-goals) | decided |
| [Pipeline](#-pipeline): [collection](#collection) | in place |
| [Pipeline](#-pipeline): the steps that call a model; [Agents](#-agents) | planned |
| [Sources](#-sources): [the posting](#the-posting), [the port](#the-port), [the errors](#the-errors), [the client](#the-client), [the connectors](#the-connectors) of [six sources](#the-sources-that-are-read) | in place |
| [Sources](#-sources): [the connectors to come](#the-sources-to-come) | planned |
| [Data](#-data): [the tables](#the-tables) of the collection, [the store](#the-store), [the migrations](#the-migrations), [the database of a developer and of the tests](#the-database-of-a-developer-and-of-the-tests) | in place |
| [Data](#-data): the tables of the steps to come | planned |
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

The first step, [collection](#collection), is in place; the steps that call a model are **planned**.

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

### Collection

`hustleops collect` reads the companies of the watchlist one after the other, each at its source, and
hands every answer to [the store](#the-store), which says what the answer changed
([ADR-0026](adr/0026-a-run-reads-every-company-and-says-what-it-could-not-read.md)).

```console
$ hustleops collect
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

- **One company does not stop the others.** A source that fails, or an answer the store does not
  keep, is one line of the summary: the error by its name, and its reason. What is kept of that company
  is not touched, and the run goes on.
- **A run is kept.** The store has, for each run, its start and its end and, for each company, the
  figures of the summary or the error and its reason.
- **A source that fails is asked again at the next run.** Under a company that was not read, the
  summary says for how many runs in a row it has not been, and when it last was: the runs the store
  keeps are what counts.
- **A board that shrinks is pointed at.** An answer that marks as gone five postings or more, and half
  or more of those the source showed before, gets a `warning:` line under its company. The postings are
  marked as gone all the same.
- **Options.** `--company NAME` reads one company of the watchlist, `--source CONNECTOR` the companies
  of one connector; both may be repeated.

| Exit code | Means |
| :---: | --- |
| `0` | every company was read, and its postings kept |
| `1` | at least one company was not read; the postings of the others are kept |
| `2` | the run did not happen because it was asked wrong: a watchlist that is refused, printed with the line of each problem, an option that names nothing, no `HUSTLEOPS_DATABASE_URL` |
| `3` | the database could not be used: it does not answer, its schema is behind (`hustleops migrate`), or it refused something during the run |

The step itself is `hustleops.pipeline.collect.collect`: it is given the companies, a source for each
connector they name, a store and a clock, and returns what it did with each company. It imports no
adapter. The command line builds what it is given: one HTTP client for the whole run, a connector of
[the registry](#the-connectors) for each connector of the watchlist, and the store on PostgreSQL. The
tests give it a source and a store that answer from a script.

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
errors, the client every connector asks its source through and the connectors of six sources are in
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
| `SourceRefusedError` | the source will not serve the request: it asks for a login, forbids, was asked too often, or the `robots.txt` of its site forbids the address | the connector stops and does not insist |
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
| It obeys the rules of a site | before the first address a connector asks on the site of a company, the `robots.txt` of that host is read, once for a run; an address it forbids is not asked, and a `Crawl-delay` longer than a second is kept, up to a minute |

- Every status the client does not ask again for comes back as an `Answer`, its status and its body: a
  `404` or a `403` as much as a `200`. What it means belongs to the connector, which knows its source.
- When the client stops asking, it raises `NoAnswerError` (no answer in time, a connection that fails,
  a server that keeps failing) or `AskedTooOftenError` (a source that keeps answering `429`, or asks to
  wait longer than a minute). A connector turns the first into `SourceUnavailableError` and the second
  into `SourceRefusedError`.
- **`robots.txt` is read on the site of a company**
  ([ADR-0027](adr/0027-robots-txt-is-read-on-the-site-of-a-company.md)). A connector whose source is
  read on the career site of each company says so (`on_a_site`), and the client asks the site for its
  rules first. They are read by [RFC 9309](https://www.rfc-editor.org/rfc/rfc9309), in
  `hustleops.adapters.robots`: the group that names `hustleops`, or the one of `*`; the longest rule
  that matches decides, `Allow` wins a tie, `*` and `$` are read. An address the rules forbid raises
  `NotAllowedError`, a refusal for the connector. A site without the file is asked; a file that moved
  is followed five times at most; a site that does not answer for its file is asked nothing else in
  that run. A host a source documents for programs is asked without its file, as the first sources
  are.
- It speaks through httpx2 ([ADR-0016](adr/0016-httpx2-speaks-http.md)), which no other module imports:
  no object and no error of the library leaves the client.
- A run makes one client and gives it to its connectors: the client remembers when each host last
  answered. It is not made for two threads.
- No test calls the network: the tests give the client a script that answers in its place and a clock
  of their own (`tests/fakes.py`), and a fixture refuses every connection
  ([ADR-0018](adr/0018-the-answers-the-tests-read-are-invented.md)).

### The connectors

A connector is a small class that implements the port for one kind of source: it knows the addresses
of the source, where the postings are in its answers, and which key becomes which field of a posting.
It reads through [the client](#the-client), and everything else is shared
(`adapters/sources/reading.py`): what each status means, how a list is read page after page, and the
error of the domain for everything that goes wrong.

| What a source does | What the connector raises |
| --- | --- |
| it answers `200` with the postings of the company, or with none | nothing: the postings, or an empty list |
| it answers `404` | `UnknownCompanyError` |
| it answers `401` or `403`, or keeps answering `429` | `SourceRefusedError` |
| the `robots.txt` of its site forbids the address, or asks for more than a minute between two requests | `SourceRefusedError`, and the address is not asked |
| it does not answer, or keeps answering `5xx`, for its postings or for its `robots.txt` | `SourceUnavailableError` |
| it answers anything else: another status, a body that is not JSON, or not XML where a feed is read, postings that are not where they were | `UnexpectedAnswerError` |
| it answers a page of its list or one of its postings with any of the above | the same error, for the whole company |
| it answers with a posting the connector cannot read: a key that is missing, a value of another type, no text | `UnexpectedAnswerError`, for the whole answer |

- **An answer is read strictly** ([ADR-0020](adr/0020-an-answer-with-one-unreadable-posting-is-refused-whole.md)).
  One posting that cannot be read refuses the answer, and the error names it: its position, its
  identifier, the key and the reason. A posting left out without a word would be taken for a job that
  was closed. A key the source adds is ignored, and kept in `raw`. An answer that gives one identifier
  to two postings is refused the same way: the identifier is what makes a posting the same from one run
  to the next.
- **The reason is a sentence of the project.** What an answer gets wrong is said in plain words, for
  whoever watches the companies and never read the model: a key that is missing, a text that is empty,
  a value that is not a text, a number, a date, an object or a list, a date without its time zone. Any
  other mistake keeps the words of pydantic.

  ```text
  posting 2 (id 4102): text: this text is empty
  posting 5 (id 4310): updated_at: this date does not say its time zone
  posting 1: id: this key is missing (and 2 more)
  ```

- **A company is read whole, in one request or in several**
  ([ADR-0029](adr/0029-a-company-may-take-several-requests-and-is-read-whole.md)). A source may show its
  postings in pages, or give the text of each at an address of its own: every request is one of the
  client, at its pace, and one that fails refuses the company for that run. A posting shown again on
  the next page exactly as it was is kept once; a source that answers every page with the same one, or
  a list whose count changes while it is read, is refused.
- **A site is named by its host.** A connector that reads the career site of a company asks for the
  host of that site, `careers.acme.example`, and writes the address around it, over HTTPS
  ([ADR-0030](adr/0030-three-more-sources-read-without-a-key.md)). A value with a scheme, a path, a port
  or a login, or the number of a machine, is refused when the watchlist is read.
- **A feed is read as XML that may do nothing**
  ([ADR-0028](adr/0028-defusedxml-reads-the-xml-of-a-source.md)). `Reading.feed` reads it through
  defusedxml, which no other module of the package imports: a feed that declares a document type or
  entities of its own is refused unread. An item of a feed is kept as JSON, each element under its
  name.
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
  connector that is added is held to the same promises. `tests/boards.py` shows the company of the
  example at each source, at every address its connector asks: the rules of a site, the pages of a
  list, each posting of it.

#### The sources that are read

Each of the six publishes the postings of a company at a documented address, for programs, without a
key. Four are read on a host of the source, and find a company by a name; two are read on the career
site of the company, and find it by its host
([ADR-0030](adr/0030-three-more-sources-read-without-a-key.md)).

| Connector | Asks | Settings of a company |
| --- | --- | --- |
| `greenhouse` | `GET https://boards-api.greenhouse.io/v1/boards/<board>/jobs?content=true` ([Job Board API](https://docs.greenhouse.io/job-board.html)) | `board`: the name of its job board |
| `lever` | `GET https://api.lever.co/v0/postings/<site>?mode=json`, or `https://api.eu.lever.co/…` ([Postings API](https://github.com/lever/postings-api)) | `site`: the name of its job site; `instance`: `eu` for a company Lever hosts in Europe, left out otherwise |
| `ashby` | `GET https://api.ashbyhq.com/posting-api/job-board/<board>` ([posting API](https://developers.ashbyhq.com/docs/public-job-posting-api)) | `board`: the name of its job board |
| `smartrecruiters` | `GET https://api.smartrecruiters.com/v1/companies/<company>/postings?offset=0&limit=100`, page after page, then `…/postings/<id>` for each posting ([Posting API](https://developers.smartrecruiters.com/docs/posting-api)) | `company`: its identifier, the last part of the address of its career page; `country`: the code of a country, `fr`, to read the postings of that country only, left out otherwise |
| `recruitee` | `GET https://<site>/api/offers/`, after the `robots.txt` of the site ([Careers Site API](https://docs.recruitee.com/reference/offers)) | `site`: the host of its career site, `acme.recruitee.com` or a domain of the company |
| `teamtailor` | `GET https://<site>/jobs.rss?offset=0&per_page=100`, page after page, after the `robots.txt` of the site ([RSS feed](https://support.teamtailor.com/en/articles/11171756-rss-feed-how-to-guide)) | `site`: the host of its career site, `acme.teamtailor.com` or a domain of the company |

| Connector | Requests to read one company |
| --- | --- |
| `greenhouse`, `lever`, `ashby` | one |
| `recruitee` | two: the rules of the site, then every offer |
| `teamtailor` | the rules of the site, then one for each hundred jobs, until a page is not full |
| `smartrecruiters` | one for each hundred postings, then one for each posting: the list has no text |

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

| Field of a posting | `smartrecruiters` | `recruitee` | `teamtailor` |
| --- | --- | --- | --- |
| the postings | the list under `content` of each page; then each posting at its own address | the list under `offers` | the `item` elements of the `channel` of each page |
| `source_id` | `id` | `id`, a number, as text | `guid` |
| `title` | `name` | `title` | `title` |
| `place` | `location.fullLocation`, or `city`, `region` and the code of `country` | the city and the country of each of `locations`; or `city` and `country` of the offer; or `location` | the `tt:city` and the `tt:country` of each `tt:location`, or its `tt:name` |
| `url` | `postingUrl` | `careers_url` | `link` |
| `text` | each of `jobAd.sections` under its title: the company, the job, the qualifications, the rest | `description`, then `requirements` | `description` |
| `published_at` | `releasedDate` | `published_at`, written `2026-12-01 09:30:00 UTC` | `pubDate`, written as mail writes a date |
| `updated_at` | none | `updated_at` | none |
| `raw` | the posting as its own address shows it | the offer | the item, as JSON: each element under its name, `tt:locations` as a list |

A place that is missing, null or empty is no place: the posting is kept, with `place` left out.

What is particular to one of them:

- **SmartRecruiters does not say that it does not know a company.** An identifier nobody has is
  answered as a company without postings is: an empty list, and no error. A company that shows nothing
  there may be a name written wrong.
- **SmartRecruiters is asked once per posting**, at every run. A posting that answers `404` at its own
  address left after the list was read, and is left out; `country` keeps a large company short.
- **Recruitee closes on 10 February 2027.** Its documentation says that every call then needs a token
  only the company can make. A company read there is from then on reported as refused, at every run,
  until the connector reads another way or is removed.
- **Teamtailor is read through its feed**, since its API asks for a key of the company.
- **The `robots.txt` of `api.smartrecruiters.com` is not read**, as that of no host a source documents
  for programs is ([ADR-0027](adr/0027-robots-txt-is-read-on-the-site-of-a-company.md)).

#### The sources to come

**Planned**, in this order ([ADR-0007](adr/0007-public-interfaces-first.md)):

| Order | Kind | Read through | A model is needed |
| :---: | --- | --- | --- |
| 1 | Job boards: Welcome to the Jungle | the interface its own pages call | no |
| 2 | The public employment service: France Travail | its API for job offers, with a key | no |
| 3 | Career sites of large companies: Workday, SuccessFactors, a system of their own | the JSON address the site calls, found by the scout agent | to configure, not to read |
| 4 | Job alerts received by email | the messages of a mailbox | no |

Two things are known to come for the sources that are read:

- **Recruitee after 10 February 2027.** The connector is read through what a company still publishes
  without a token, or removed, in a decision record of its own.
- **Only what is new at SmartRecruiters.** The text of a posting that is already kept is asked again at
  every run. Asking only for what is new or changed needs the store to tell a connector what it holds
  ([ADR-0029](adr/0029-a-company-may-take-several-requests-and-is-read-whole.md)).

The settings of every company form the watchlist, a [private file](#-configuration-and-secrets); the
repository holds an example of it.

## 💾 Data

PostgreSQL ([ADR-0005](adr/0005-postgresql.md)), spoken to with psycopg, in plain SQL
([ADR-0022](adr/0022-psycopg-speaks-to-postgresql-in-plain-sql.md)). What the collection needs is in
place: the tables, the port of the store and its adapter, the migrations. The tables of the steps that
call a model are planned.

### The tables

| Table | Holds | State |
| --- | --- | --- |
| `company`, `source` | who is watched, and through which connector and settings | in place |
| `posting` | a posting of a source, under its identifier there: when it was first and last seen, when it was found gone | in place |
| `posting_version` | each content a posting had: its fields, its content hash, the answer of the source as it came, the run that read it | in place |
| `run`, `run_source` | each run of the collection; for each company of the run, the figures of its answer, or the error and its reason | in place |
| `schema_migration` | the migrations the database was given, each with the hash of its text | in place |
| `extraction` | the typed fields of a posting, with the version of the prompt and of the schema that produced them | planned |
| `match` | a score, its reasons and its deal-breakers, with the version of the agent and of the profile | planned |
| `decision` | what the person answered, and when | planned |
| `model_call` | each call of a model with its tokens, its cost, its duration and its trace | planned |

Nothing is overwritten: a posting that changes gets a new version and keeps the others, and a new
extraction or a new match will be a new row, so that two versions of a prompt can be compared on the
same postings.

### The store

`hustleops.ports.store.Store` is what the collection asks of whatever keeps the postings.

```python
class Store(Protocol):
    def start_run(self, *, at: datetime) -> int: ...

    def keep(
        self, *, run: int, company: Company, postings: Sequence[Posting], at: datetime
    ) -> Figures: ...

    def keep_failure(
        self,
        *,
        run: int,
        company: Company,
        error: SourceError | StoreError,
        at: datetime,
    ) -> None: ...

    def finish_run(self, *, run: int, at: datetime) -> None: ...

    def kept(self, *, company: Company) -> Sequence[Kept]: ...

    def streak(self, *, company: Company) -> Streak | None: ...
```

`keep` is given one whole answer of a source, every posting it shows for a company, and says what the
answer changed ([ADR-0024](adr/0024-a-posting-is-kept-once-and-its-changes-are-versions.md)). A posting
is the same from one answer to the next when it has the same company, the same source (its connector
and its settings) and the same identifier at that source.

| A posting of the answer, or of the store | What is kept | Counted as |
| --- | --- | --- |
| never kept before | the posting, with its content as version 1 | `new` |
| kept, with the content hash of its last version | the moment it was last seen | |
| kept, with another content hash | a new version; the others are not touched | `changed` |
| kept, not marked as gone, missing from the answer | the moment it was found gone | `gone` |
| marked as gone, and in the answer again | the mark is lifted | `back` |

- The answer is kept whole or not at all, in one transaction, with its figures
  (`hustleops.domain.history.Figures`: `read`, `new`, `changed`, `gone`, `back`).
- `keep_failure` keeps that a run has no postings for a company, with the name of the error and its
  reason: the source did not answer, or the store itself did not keep the answer. What is kept of the
  postings does not change: none is gone because its source failed.
- `kept` returns every posting kept for a company, also those that are gone, each with its versions
  (`hustleops.domain.history.Kept`).
- `streak` says for how many runs in a row a company has not been read, and when it last was
  (`hustleops.domain.history.Streak`), from the runs that asked for it; it returns nothing for a company
  whose last answer was kept, and for one no run asked for.
- Every moment is given by whoever calls, with its time zone: the store has no clock of its own.
- The store refuses with a `ValueError`, before it writes anything, an answer that names an identifier
  twice or holds the posting of another company or source.
- An adapter that cannot do what it is asked raises a `StoreError` (`hustleops.domain.errors`), never
  the error of its driver, and never with the address of the database, which carries a password.

| Error | Raised when | What follows |
| --- | --- | --- |
| `StoreUnavailableError` | the database cannot be reached, or its address is not one | a database to start, or an address to correct |
| `SchemaBehindError` | the database has not been given every migration of the package | `hustleops migrate` |
| `SchemaDiffersError` | the database holds a migration the package does not have, or one whose text changed | a newer package to install, or a migration that was edited to put back |
| `StoreError` | the database refused a statement | nothing was kept of the answer; the reason is the one PostgreSQL gave |

The adapter is `hustleops.adapters.postgres.store.PostgresStore`, opened with
`PostgresStore.open(url=...)`, which refuses a database that is behind. The tests have a second one,
`MemoryStore` in `tests/fakes.py`, and run the tests of the port on both.

### The migrations

A migration is a SQL file of the package, `src/hustleops/adapters/postgres/migrations/NNNN_a_few_words.sql`,
and `hustleops migrate` applies the ones the database of `HUSTLEOPS_DATABASE_URL` does not have yet, in
their order ([ADR-0023](adr/0023-migrations-are-sql-files-applied-in-order.md)).

```console
$ hustleops migrate
applied 0001_companies_postings_and_runs
the schema is up to date: 1 of 1 migrations, 1 applied now
```

- Each migration runs in one transaction with the row that remembers it; a lock of the database keeps
  two `migrate` from running at once.
- A migration is never changed once it was applied: the next one corrects it.
- Nothing else changes the schema. A command that needs the store stops on a database that is behind,
  and names this command.
- The command answers `0` when the schema is up to date, `2` when the variable is not set, `3` when the
  database cannot be reached or refuses.

### The database of a developer and of the tests

[`compose.yaml`](../compose.yaml) describes one PostgreSQL 18, pinned by the digest of its image, that
listens on `127.0.0.1:54320` only ([ADR-0025](adr/0025-the-store-is-tested-on-a-real-postgresql.md)).
`make db` starts it and applies the migrations; `make db-stop` stops it, and its volume keeps what it
holds. CI runs the same image as a service container of the Test job.

The tests of the store run against that server and never against a database that was there before
them: they create each database they use, under a name drawn at random, and drop it. Without a server
they are skipped on a laptop, with the command that starts one, and fail in CI.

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

- **The watchlist and the connectors.** Each company of a watchlist is also held to
  [the registry](#the-connectors): it names a connector of the package, and gives the settings that one
  asks for.

  ```text
  conf/local/watchlist.toml:4: connector: the package has no connector of this name; it has ashby, greenhouse, lever, recruitee, smartrecruiters, teamtailor
  conf/local/watchlist.toml:12: settings.bord: this key is not known here
  ```

- **One reading says it all.** What the shape of the file refuses and what the connectors refuse are
  listed together, in the order of the file: a key written wrong in one company does not put off the
  connector nobody wrote in another to the next reading. A company whose own name, connector or
  settings cannot be read is said by the shape alone: there is nothing yet a connector could be asked
  about.

- **The examples.** A test reads them with the functions that read a private file: an example that no
  longer fits fails the suite. What they name at a source is invented, so that an example copied and run
  as it is asks for no real company.
- **The profile** is plain words today: what is wanted, what is refused, and the experience. Its typed
  fields, those a rule settles without a model, arrive with the step that matches.
- **The tokens.** Each is optional until a step needs it, and none is ever printed: a token shows as
  stars in a message, a log or a traceback. The package reads no `.env` file by itself:
  `uv run --env-file .env`, or Docker Compose, gives it its environment.
- **The database.** `HUSTLEOPS_DATABASE_URL` is written
  `postgresql://<user>:<password>@<host>:<port>/<database>`. An error that speaks of the database
  never shows it, and hides the password in what the driver says.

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
│   │   ├── history.py                      what is kept of a posting: its versions, and the figures
│   │   │                                   of an answer
│   │   └── errors.py                       the errors of a source and of the store, each with a name
│   ├── ports/                              what the domain asks of the outside world
│   │   ├── source.py                       the port a connector implements
│   │   └── store.py                        the port of whatever keeps the postings and the runs
│   ├── adapters/                           how the package speaks to the outside world
│   │   ├── http_client.py                  the one HTTP client of the connectors, and its manners
│   │   ├── robots.py                       the rules of a site: its robots.txt, read by RFC 9309
│   │   ├── sources/                        the connectors, and the registry that names them
│   │   │   ├── connector.py                what every connector is: a name, its settings, the port
│   │   │   ├── reading.py                  what the connectors share: a status or an answer that
│   │   │   │                               cannot be read becomes an error of the domain; a list
│   │   │   │                               read in pages, a feed, the host of a site
│   │   │   ├── greenhouse.py               the Job Board API of Greenhouse
│   │   │   ├── lever.py                    the Postings API of Lever
│   │   │   ├── ashby.py                    the posting API of Ashby
│   │   │   ├── smartrecruiters.py          the Posting API of SmartRecruiters: a list, then each posting
│   │   │   ├── recruitee.py                the Careers Site API of Recruitee, on the site of a company
│   │   │   └── teamtailor.py               the RSS feed of a career site of Teamtailor
│   │   └── postgres/                       the store on PostgreSQL, in plain SQL
│   │       ├── connection.py               a connection, and an address that is never shown
│   │       ├── schema.py                   the migrations: which are waiting, and how one is applied
│   │       ├── store.py                    the adapter of the port
│   │       └── migrations/                 the SQL files, numbered, that make the schema
│   ├── pipeline/                           the steps of the pipeline, on the ports they are given
│   │   └── collect.py                      a run of collection: each company read and kept, or the
│   │                                       reason it was not
│   ├── settings.py                         the tokens of the environment, and the two private files
│   ├── cli.py                              the command line: its options, its commands, its
│   │                                       entry point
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
│   ├── conftest.py                         what holds for every test: none of them calls the network,
│   │                                       and the ones that need a database get one of their own
│   ├── database.py                         the PostgreSQL of the tests: where it is, and the databases
│   │                                       they create and drop
│   ├── fakes.py                            what the tests give in place of the world: a source and a
│   │                                       network that answer from a script, a host per source, a
│   │                                       clock that does not wait, a store in memory
│   ├── boards.py                           the board of the example company at each source: what it
│   │                                       shows, and what the source answers at each address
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
├── compose.yaml                            the PostgreSQL of a developer, started by `make db`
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
or output; `ports/` says what the domain asks of a source and of a store, and later of a model, a
notifier and a tracker. `settings.py` stands at the edge: it reads the environment and the private files, and hands
the domain its typed objects, and holds the watchlist to the connectors of the package. `adapters/`
holds what speaks to the outside world: today the HTTP client, the connectors of six sources and the
store on PostgreSQL, then the connectors of the other sources and an adapter for Claude, Telegram and
Notion.
`pipeline/` holds the steps: today collection, which works through the two ports it is given and
imports no adapter; `cli.py` builds the adapters and hands them over. The next layers arrive with the
agents and their tools.
The imports point inward: the domain imports nothing else of the package, a port only the domain, an
adapter and a step the two of them, and a test fails when one of them points outward.

## 🚦 Quality gates

The Lint and Test jobs of CI run locally with `make check`, through the same pre-commit configuration
and with the same versions of the tools: those of `uv.lock` for Ruff, ty and pytest, the `rev` of the
configuration for the other hooks. `make build` and `make links` repeat the two other jobs, the build and
the link check:

| Area | Tools |
| --- | --- |
| Python | Ruff (lint and format) and ty (types), with the rules of the maintainer's uv template, kept whole: typed signatures everywhere; pytest on Python 3.12, 3.13 and 3.14, with branch coverage of `src/` and `tools/` in the summary of a run; pytest also reads the imports of the domain, of the ports, of the adapters and of the pipeline: none points outward; a fixture refuses, for every test, to open a connection or to look up a name |
| Database | the store is tested against a real PostgreSQL, the image of `compose.yaml` on a laptop and in CI, in databases the tests create and drop; the tests of the port also run on the store in memory the other tests use; pytest compares the image, the port and the address that `compose.yaml`, the workflow, the Makefile and `.env.example` name; check-jsonschema reads `compose.yaml` against the Compose specification |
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
    MONTH["1st and 15th"] --> DEP["Dependabot: actions · uv · pre-commit · compose"]
```

| Workflow | Trigger | Does |
| --- | --- | --- |
| `ci.yml` | push to `main`, pull requests, called by `release.yml` | the hooks, the commit messages of the branch, pytest on each supported Python, with a PostgreSQL beside it and its coverage, builds the wheel and the source archive, runs the wheel and uploads both as an artifact; its last job, `CI`, is the check the ruleset of `main` requires |
| `release.yml` | tag `vX.Y.Z` | runs the jobs of `ci.yml` on the tagged commit; when they pass, checks that the tag is the version of `pyproject.toml`, has its notes and is on `main`, then builds the package, attests provenance, publishes the release with the changelog section as notes |
| `links.yml` | weekly, Markdown pull requests | checks the links and anchors of the documents with lychee, except the addresses `.lychee.toml` leaves out |

**Supply-chain hardening:** every action is pinned to a full commit SHA (Dependabot keeps them current
with a 7-day cooldown, and GitHub refuses a run that calls an action by tag), the image of PostgreSQL is
pinned by its digest, `permissions` default to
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
