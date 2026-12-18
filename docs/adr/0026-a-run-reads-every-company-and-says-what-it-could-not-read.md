# ADR-0026: A run reads every company, and says what it could not read

**Status:** Accepted · **Date:** 2026-12-18

## Context

`hustleops collect` reads the companies of a watchlist one after the other, each at its source. A
source can refuse, not answer, or answer in a shape its connector does not read
([ADR-0020](0020-an-answer-with-one-unreadable-posting-is-refused-whole.md),
[ADR-0021](0021-a-source-that-does-not-answer-has-its-own-error.md)); the database can refuse an
answer, or be away. The command will run on a schedule, with nobody watching. Four questions had to be
settled: what a failure does to the rest of the run, how a person or a scheduler learns of it, what
happens to a source that fails run after run, and what is said of a board that suddenly shows far
fewer postings, which is what a source read in part would look like.

## Decision

- **One company does not stop the others.** A source that fails, or an answer the store does not
  keep, is one line of the result, and the run goes on. The postings kept for that company are not
  touched: none is gone because of a failure
  ([ADR-0024](0024-a-posting-is-kept-once-and-its-changes-are-versions.md)).
- **A run is kept with what it did.** For each company, the store keeps the figures of its answer
  (postings read, new, changed, gone, back) or the name of the error and its reason. The command prints
  the same, one line per company and a line of totals, on the standard output; what stops a run before
  it reads anything goes to the error output.
- **The exit code says how far the run went.**

  | Code | Means |
  | :---: | --- |
  | `0` | every company was read, and its postings kept |
  | `1` | at least one company was not read; the postings of the others are kept |
  | `2` | the run did not happen because it was asked wrong: a watchlist that is refused, an option that names nothing, no address of a database |
  | `3` | the database could not be used: it does not answer, its schema is behind, or it refused something during the run |

- **A source that fails is asked again at the next run**, as if nothing had happened: no company is
  set aside, and no wait grows from one run to the next. The summary says, under a company that was not
  read, for how many runs in a row it has not been and when it last was. This is computed from the runs
  the store keeps, not from a counter of its own. The exit code does not depend on it.
- **A board that shrinks is pointed at, and kept.** When an answer marks as gone five postings or more,
  and half or more of those the source showed before it, the summary says so under the company. The
  postings are marked as gone all the same, and the run counts the company as read.
- **The step works through its ports.** `hustleops.pipeline.collect` is given the sources and the
  store; the command line builds one HTTP client for the run, a connector of the registry for each
  connector the watchlist names, and the store on PostgreSQL.

## Consequences

- ✅ A source that is down for a day costs the postings of one company for a day, and nothing else.
- ✅ A scheduler needs the exit code only, and a person the few lines the command prints; both can be
  read again later in the database.
- ✅ Every company that was not read is named with its reason, and every company that was read with
  the number of its postings: a board that no longer returns what it did shows in the figures.
- ✅ The step is tested without a network and without a database, on a source and a store that answer
  from a script.
- ⚠️ A source that is closed for good is asked at every run until a person takes it out of the
  watchlist: the summary is the only thing that says so. Alerts come with the server.
- ⚠️ Code `1` does not tell a source that was down once from one that has been down for a month, and
  code `3` does not tell a database that refused one answer from one that went away: the lines do.
- ⚠️ The warning is a threshold chosen without data. A board that really closes half of its postings
  is pointed at, and a board read in part that loses four postings is not.
- ⚠️ The companies are read one at a time: a watchlist of hundreds of companies takes minutes, the
  pause between two requests to one host included.
