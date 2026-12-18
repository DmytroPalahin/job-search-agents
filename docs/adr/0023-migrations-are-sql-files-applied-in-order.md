# ADR-0023: Migrations are SQL files, applied in order

**Status:** Accepted · **Date:** 2026-12-18

## Context

The schema of the database changes through migrations kept in the repository
([ADR-0005](0005-postgresql.md)); the tool was left open. The statements of the store are plain SQL
([ADR-0022](0022-psycopg-speaks-to-postgresql-in-plain-sql.md)), so nothing describes the tables in
Python. The choice was between:

- Alembic: the usual tool, which brings SQLAlchemy and Mako with it, and whose best part, a migration
  written from the difference between the classes and the database, needs classes the package does
  not have;
- a smaller tool of migrations: one more dependency for what is a table and a loop;
- SQL files, applied in order by a few lines of the package.

Two more questions came with it: who applies a migration, and what happens when the database and the
package do not agree.

## Decision

A migration is a file `NNNN_a_few_words.sql` in `src/hustleops/adapters/postgres/migrations/`, numbered
from 0001 without a gap. The files are part of the package: an installed `hustleops` carries them.

- **`hustleops migrate`** applies the migrations the database does not have yet, in their order, and
  nothing else changes the schema. `make db` starts the database of a developer and runs it.
- Each migration runs in one transaction, with the row that remembers it in the table
  `schema_migration`: its number, its name, the SHA-256 of its text and the moment. A migration that
  fails leaves nothing of itself.
- A lock of the database is held for the time of the command: two `migrate` at once apply each
  migration once.
- A migration is never changed once it was applied. One whose text is no longer the one the database
  was given is refused (`SchemaDiffersError`), and so is a database that holds a migration the package
  does not have: it was made by a newer version. A mistake is corrected by the next migration.
- The store does not open on a database that is behind: it raises `SchemaBehindError`, which names the
  migrations to apply and the command. A command that collects never changes the schema by itself.

## Consequences

- ✅ No dependency, and a migration is the SQL PostgreSQL runs: nothing to translate when reading it.
- ✅ A person decides when the schema changes: an upgrade of the package does not alter a database at
  its first run, and a backup can be taken between the two.
- ✅ A database and a package that do not agree say so at once, with what to do, instead of failing on
  a statement later.
- ⚠️ There is no way back: a migration is undone by another one, or by a backup.
- ⚠️ Nothing writes a migration from a difference: each one is written by hand, and the tests of the
  store are what says it fits the statements.
- ⚠️ A statement that PostgreSQL refuses inside a transaction (`CREATE INDEX CONCURRENTLY`) cannot be a
  migration as it is: the day one is needed, the few lines learn it.
- ⚠️ The few lines are code of the package to keep and to test, where a tool would be configured.
