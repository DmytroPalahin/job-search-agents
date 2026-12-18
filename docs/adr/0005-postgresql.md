# ADR-0005: PostgreSQL as the store

**Status:** Accepted · **Date:** 2026-12-18

## Context

The store keeps the postings and their history, the fields extracted from them, the scores, the
decisions, the runs and the cost of every call of a model. The collection, the bot and the command line
write at the same time. A posting arrives as JSON whose shape depends on its source. A search by meaning
over the postings may come later. The choice was between SQLite, which is a file and needs no service,
PostgreSQL, and a document store.

## Decision

PostgreSQL, from the first milestone, and the same engine in the tests, on a laptop and on the server.
The schema changes through migrations kept in the repository. A posting is stored as the source gave it,
in a JSON column, beside typed columns for what is queried. The vector extension is added the day a
search by meaning is built, not before.

## Consequences

- ✅ One engine everywhere: a query that passes its test is the query that runs.
- ✅ Several writers at once, JSON columns and, when needed, vectors, without a second database.
- ✅ Nothing is overwritten cheaply: a new extraction or score is a new row to compare with the last.
- ⚠️ A service to run, back up and upgrade, where SQLite would be a file to copy.
- ⚠️ The tests that touch the store need a database: they are slower, and CI starts a container.
- ⚠️ A contributor needs Docker to run them.
