# ADR-0018: The answers the tests read are invented

**Status:** Accepted · **Date:** 2026-12-18

## Context

A connector is tested on what its source answers, and no test calls the network: a test that did would
depend on the day it runs and would ask a source for nothing. The answer has to be kept in the
repository, and the repository is public and holds nothing of the person who runs the agents, not even
the name of a company they follow. The choice was between:

- a library that records the real answer whole and plays it back (cassettes): the company, its postings
  and the names in them are then committed;
- an answer written as Python, in the test: nothing real, but long, and hard to compare with what a
  source sends;
- a file per answer, written by hand in the shape of the source.

## Decision

A file per source and per case, `tests/answers/<connector>/<case>.json`: the body of one answer, as JSON,
in the shape the source gives and with nothing real in it. The company, the postings, the people and the
identifiers are invented; the addresses keep the host of the source and an invented company.

An answer is made from a real one, read once and by hand, which is never committed: everything real is
replaced, and the answer is cut down to the few postings a test needs.
[CONTRIBUTING.md](../../CONTRIBUTING.md#recorded-answers) gives the steps.

The tests give the client a script in place of the network, and a fixture refuses, for every test, to
open a connection or to look up a name.

## Consequences

- ✅ No real company, posting or person is in the repository, in the history or in the output of a test.
- ✅ An answer is a file to read: a review sees what a test is given, and a diff shows what changed.
- ✅ A test that forgets the script fails before a byte leaves.
- ⚠️ An invented answer follows the source only as well as it was copied: a field the source added or
  dropped is seen by a person who reads a real answer again, by no test.
- ⚠️ Writing one takes care, and takes it again each time a source changes its shape.
