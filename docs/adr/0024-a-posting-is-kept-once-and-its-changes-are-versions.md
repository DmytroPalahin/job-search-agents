# ADR-0024: A posting is kept once, and its changes are versions

**Status:** Accepted · **Date:** 2026-12-18

## Context

A source returns, at each run, every posting it shows for a company. The store must say which of them
are new, keep one that was collected twice once, keep the history of one that changed, and know which
ones are no longer shown. Three questions had to be settled: what makes two postings of two answers the
same posting, what is kept when one changes, and when one counts as gone.

The content hash ([ADR-0014](0014-a-content-hash-of-what-a-person-reads.md)) says whether a posting
changed for a person who reads it. An answer with a posting that cannot be read is refused whole
([ADR-0020](0020-an-answer-with-one-unreadable-posting-is-refused-whole.md)), and a source that does
not answer raises an error ([ADR-0021](0021-a-source-that-does-not-answer-has-its-own-error.md)): the
store only ever sees whole answers.

## Decision

- **The same posting** is the same company of the watchlist, read at the same source (its connector
  and its settings), under the same identifier at that source. The tables follow: a `company` has its
  `source`s, a `source` its `posting`s.
- **A posting is kept once**, with the moment it was first seen, the moment it was last seen, and the
  moment it was found gone, if it is.
- **Each content is a version.** A posting whose content hash is the one of its last version is marked
  as seen, and nothing else is written: its dates and the answer as it came are those of the first time
  this content was read. A posting whose hash changed gets a new version, with every field, the answer
  of the source and the run that read it; the versions before it are never touched. A content that
  comes back after another one is a new version: the history says what the source showed and when.
- **Gone** is what a whole answer no longer holds: the posting is marked with the moment of that
  answer, and stays in the store. A source that failed changes nothing. A posting that is back loses
  the mark and is counted as back.
- **An answer is kept whole or not at all**, in one transaction, with its figures: how many postings
  were read, and how many of them are new, changed, gone and back. A run keeps these figures for each
  company it read, and for each one it could not read the name of the error and its reason.
- **The store refuses an answer it cannot keep** before it writes anything: one that names an
  identifier twice, one that holds the posting of another company or source, and a moment without a
  time zone.

## Consequences

- ✅ A posting collected a hundred times is one row and one version: the steps that call a model run on
  what is new or changed, and on nothing else.
- ✅ What a posting said on a given day can be read again, with the answer of the source as proof.
- ✅ No posting is gone because its source was down or its answer could not be read.
- ✅ The figures of a run are stored facts: the next run and a person read them without the logs.
- ⚠️ A company that is renamed in the watchlist, or read with other settings, is a new company or a
  new source: its postings are collected again as new, and those of the former one stay as they were,
  never marked as gone, since nothing reads them any more.
- ⚠️ The answer of a source is kept once per content: a key that moves without the content, a counter
  of views, is not followed.
- ⚠️ The moment a posting was gone is forgotten when it comes back: only the figures of the runs say
  that it left and returned.
- ⚠️ A board read in part would mark the rest as gone, and the store cannot tell: a connector must
  return the whole board or raise. The figures of each run are what shows a board that shrank.
