# ADR-0008: The Notion tracker is read and written

**Status:** Accepted · **Date:** 2026-12-18

## Context

The applications already made are followed in a Notion database, filled by hand: the company, the job,
the date, the state. Keeping a second list in HustleOps would mean two lists that drift apart. That
database is also the only labelled data the project has before its first run: postings a person chose to
apply to.

## Decision

The tracker stays the place where an application is followed, and HustleOps both writes and reads it.
It writes: a posting marked as applied in the bot becomes a row. It reads: a company or a posting
already in the tracker is recognised and not sent again, and the rows of the past are the first
evaluation set.

The tracker sits behind a port, with Notion as its adapter, and the names of the columns are private
configuration. The store of the project remains the reference for postings, scores and decisions; the
tracker is the reference for what happens to an application afterwards.

## Consequences

- ✅ An application is entered once, with one tap.
- ✅ An evaluation set exists from the first day.
- ✅ A posting already applied to is not delivered again.
- ⚠️ The project depends on the Notion API and on the shape of one database.
- ⚠️ Recognising a past application in a new posting (a company, a title) is approximate: it needs rules
  and tests of its own.
- ⚠️ These rows are personal: they never enter the repository, and the tests use invented ones.
