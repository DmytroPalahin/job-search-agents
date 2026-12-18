# ADR-0021: A source that does not answer has its own error

**Status:** Accepted · **Date:** 2026-12-18

## Context

The port of a source came with three errors: the source refuses, the answer has another shape, the
source does not know the company. Each one says what to do next: stop insisting, repair a connector,
correct the watchlist. The client of the connectors
([ADR-0017](0017-one-polite-client-for-every-connector.md)) gives up in two ways. A source that keeps
saying it was asked too often is a refusal. A source that does not answer in time, whose connection
fails or whose server keeps failing is none of the three: nothing was refused, there is no answer to
have a shape, and the company may well be there. The choice was between:

- calling it a refusal: an outage of ten minutes would then read as a source that turned the project
  away;
- calling it an unexpected answer: somebody would look for a connector to repair;
- a fourth error.

## Decision

A fourth error of the domain, `SourceUnavailableError`: the source did not answer. Nothing is to be
corrected, and the next run asks again.

## Consequences

- ✅ Each error still says one thing to do: correct the watchlist, repair the connector, stop, or wait.
- ✅ An outage of a source is not counted against a connector or against a watchlist.
- ⚠️ Whoever handles the errors of a source handles four of them.
- ⚠️ A source that is unavailable run after run is something only the report of the runs can show; no
  error says it.
