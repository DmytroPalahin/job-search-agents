# ADR-0025: The store is tested on a real PostgreSQL, in databases the tests own

**Status:** Accepted · **Date:** 2026-12-18

## Context

The statements of the store are SQL in strings
([ADR-0022](0022-psycopg-speaks-to-postgresql-in-plain-sql.md)): only PostgreSQL says whether they are
right, and the tests were promised the engine that runs ([ADR-0005](0005-postgresql.md)). A developer
also needs a database to run the package against. The questions were where that PostgreSQL comes from,
on a laptop and in CI, which version it is, and what keeps a test away from a database that holds the
postings of a person. The choice was between:

- a container started by the tests themselves (`testcontainers`): one more development dependency, the
  Docker socket in the hands of the tests, and a start of several seconds at each run;
- a PostgreSQL the tests install and start (`pytest-postgresql`): its programs on every machine;
- a store in memory only: fast, and it checks no statement;
- one server that Docker Compose starts for a developer and that CI runs as a service container, on
  which the tests create what they need.

## Decision

- **`compose.yaml`** describes the database of a developer: one PostgreSQL, named by its version and
  by the digest of its image, published on `127.0.0.1:54320` only, with its data in a volume.
  `make db` starts it and applies the migrations; `make db-stop` stops it and keeps the data.
- **PostgreSQL 18.** Version 19 was released a month before this record and has had no corrective
  release yet. A new major version does not read the files of the former one: moving to it is a
  decision, and Dependabot proposes the minor versions only.
- **CI** runs the same image as a service container of the Test job. Dependabot reads `compose.yaml`
  and not the workflow: a test fails when the two name different images, and the pull request that
  moves one moves the other.
- **The tests own their databases.** They are given a server, the one of `compose.yaml` or the one
  `HUSTLEOPS_TEST_DATABASE_URL` names, and create on it each database they use, under a name drawn at
  random; all of them are dropped when the tests end. They never read `HUSTLEOPS_DATABASE_URL`, and
  `make db` does not either.
- **Without a server**, the tests that need one are skipped on a laptop, with the command that starts
  it, and fail in CI: a run cannot be green without having checked the store.
- **The port has a second implementation**, a store in memory that lives with the tests. The tests of
  the port run on both, so a test of a command may use the one in memory and still say something of
  PostgreSQL.

The rule that no test calls the network stays ([ADR-0018](0018-the-answers-the-tests-read-are-invented.md)):
the fixture that refuses a connection made by Python is not lifted. The driver connects outside
Python, to a server of the machine, and an address of the tests names its host by its number, since
looking a name up is refused.

## Consequences

- ✅ A statement is checked by the engine, and the version, that will run it.
- ✅ No new dependency: the tests use the driver of the package.
- ✅ One command gives a developer a database with its schema, and the tests the server they need.
- ✅ A test cannot empty a database a person uses: it only writes to what it created.
- ⚠️ A contributor needs Docker, or a PostgreSQL to name, to run the tests of the store: without one,
  `make test` passes with these tests skipped, and the summary of the run is what says so.
- ⚠️ The image is written in two files, and one of them is moved by hand.
- ⚠️ The fixture does not see a connection of the driver: what keeps a test on this machine is the
  address it is given.
- ⚠️ The port 54320 is taken on the machine while the database runs.
