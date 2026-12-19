# 🧭 Decision records

One record per decision that shapes HustleOps: what was true when it was taken, what was chosen, and what
it brings (✅) and costs (⚠️). [ADR-0001](0001-record-architecture-decisions.md) says why they are kept.
[ARCHITECTURE.md](../ARCHITECTURE.md) describes the design these decisions add up to.

| Record | Decision | Status |
| --- | --- | --- |
| [ADR-0001](0001-record-architecture-decisions.md) | Record architecture decisions | Accepted |
| [ADR-0002](0002-collect-without-a-model.md) | Collect postings without a model | Accepted |
| [ADR-0003](0003-claude-behind-a-port.md) | Claude behind a port | Accepted |
| [ADR-0004](0004-agent-loop-by-hand-then-langgraph.md) | An agent loop written by hand, then LangGraph | Accepted |
| [ADR-0005](0005-postgresql.md) | PostgreSQL as the store | Accepted |
| [ADR-0006](0006-telegram-first.md) | Telegram first, a dashboard later | Accepted |
| [ADR-0007](0007-public-interfaces-first.md) | Public interfaces first | Accepted |
| [ADR-0008](0008-notion-tracker-read-and-written.md) | The Notion tracker is read and written | Accepted |
| [ADR-0009](0009-a-server-with-docker-compose.md) | A server with Docker Compose | Accepted |
| [ADR-0010](0010-public-apache-2-0-and-pypi.md) | A public repository, Apache-2.0, on PyPI from the first working release | Accepted |
| [ADR-0011](0011-typed-objects-are-pydantic-models.md) | Typed objects are pydantic models | Accepted |
| [ADR-0012](0012-a-package-in-layers.md) | A package in layers, the domain in the middle | Accepted |
| [ADR-0013](0013-a-synchronous-port-for-a-source.md) | A synchronous port for a source | Accepted |
| [ADR-0014](0014-a-content-hash-of-what-a-person-reads.md) | A content hash of what a person reads | Accepted |
| [ADR-0015](0015-private-files-in-toml-in-conf-local.md) | Private files in TOML, in conf/local | Accepted |
| [ADR-0016](0016-httpx2-speaks-http.md) | httpx2 speaks HTTP | Accepted |
| [ADR-0017](0017-one-polite-client-for-every-connector.md) | One polite client for every connector | Accepted |
| [ADR-0018](0018-the-answers-the-tests-read-are-invented.md) | The answers the tests read are invented | Accepted |
| [ADR-0019](0019-a-registry-of-connectors-checked-when-the-watchlist-is-read.md) | A registry of connectors, checked when the watchlist is read | Accepted |
| [ADR-0020](0020-an-answer-with-one-unreadable-posting-is-refused-whole.md) | An answer with one unreadable posting is refused whole | Accepted |
| [ADR-0021](0021-a-source-that-does-not-answer-has-its-own-error.md) | A source that does not answer has its own error | Accepted |
| [ADR-0022](0022-psycopg-speaks-to-postgresql-in-plain-sql.md) | psycopg speaks to PostgreSQL, in plain SQL | Accepted |
| [ADR-0023](0023-migrations-are-sql-files-applied-in-order.md) | Migrations are SQL files, applied in order | Accepted |
| [ADR-0024](0024-a-posting-is-kept-once-and-its-changes-are-versions.md) | A posting is kept once, and its changes are versions | Accepted |
| [ADR-0025](0025-the-store-is-tested-on-a-real-postgresql.md) | The store is tested on a real PostgreSQL, in databases the tests own | Accepted |
| [ADR-0026](0026-a-run-reads-every-company-and-says-what-it-could-not-read.md) | A run reads every company, and says what it could not read | Accepted |
| [ADR-0027](0027-robots-txt-is-read-on-the-site-of-a-company.md) | robots.txt is read on the site of a company | Accepted |
| [ADR-0028](0028-defusedxml-reads-the-xml-of-a-source.md) | defusedxml reads the XML of a source | Accepted |
| [ADR-0029](0029-a-company-may-take-several-requests-and-is-read-whole.md) | A company may take several requests, and is read whole | Accepted |
| [ADR-0030](0030-three-more-sources-read-without-a-key.md) | Three more sources, read without a key | Accepted |

## 📝 Add a record

1. Take the next number and name the file `NNNN-a-few-words.md`.
2. Write it as the others are written:

   ```markdown
   # ADR-NNNN: The decision, as a title

   **Status:** Accepted · **Date:** YYYY-MM-DD

   ## Context

   ## Decision

   ## Consequences
   ```

3. Add its line to the table above, and commit both in the pull request that makes the decision.

A record is not rewritten when a decision changes. Write a new one, and give the old one the status
`Superseded by ADR-NNNN`, here and in its file: the reasons of the first decision stay readable.
