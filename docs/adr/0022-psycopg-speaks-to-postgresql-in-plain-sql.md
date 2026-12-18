# ADR-0022: psycopg speaks to PostgreSQL, in plain SQL

**Status:** Accepted · **Date:** 2026-12-18

## Context

The store is PostgreSQL ([ADR-0005](0005-postgresql.md)), and the package needs a way to speak to it.
What the store asks is small: a dozen statements that insert, update and read a few tables, each answer
of a source kept in one transaction, and JSON columns. The port is synchronous, like the one of a
source ([ADR-0013](0013-a-synchronous-port-for-a-source.md)). The choice was between:

- an object-relational mapper (the ORM of SQLAlchemy): the tables described a second time as classes,
  a session to understand, and SQL that is no longer the one a person wrote;
- a query builder (SQLAlchemy Core): the statements written as Python, portable to engines the project
  does not use;
- `asyncpg`: fast, and asynchronous only;
- `psycopg` 3: the driver of PostgreSQL, synchronous or asynchronous, typed, with parameters sent apart
  from the statement and JSON adapted both ways.

## Decision

`psycopg`, from 3.3, with its `binary` extra, used without `await`. The statements are SQL, written in
the adapter that runs them.

One folder imports it, `hustleops.adapters.postgres`. No object and no error of the driver leaves it:
whoever calls gets a typed object of the domain or a `StoreError`, with a name for what a person can
act on (`StoreUnavailableError`, `SchemaBehindError`, `SchemaDiffersError`). The address of the database
carries a password: an error never shows it, and what the driver says of an address it could not read
is not repeated, since it quotes the address.

## Consequences

- ✅ The statement that is tested is the statement that runs, and it reads as what it does.
- ✅ Two packages in the lock on a Mac or a Linux server, `psycopg` and `psycopg-binary`; nothing to
  compile and no library of PostgreSQL to install first.
- ✅ A value never becomes a part of a statement: the driver sends it apart.
- ✅ Another driver, or a mapper the day the statements are many, would be the matter of one folder.
- ⚠️ A statement is a string: a mistake in it is found when it runs. The adapter is therefore tested
  against a real PostgreSQL ([ADR-0025](0025-the-store-is-tested-on-a-real-postgresql.md)).
- ⚠️ A table or a column that is renamed is renamed by hand in each statement that names it.
- ⚠️ `psycopg-binary` carries its own copy of the client library of PostgreSQL and of OpenSSL: a fix
  of one of them arrives with a release of the wheel, not with the system.
