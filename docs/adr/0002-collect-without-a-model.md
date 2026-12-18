# ADR-0002: Collect postings without a model

**Status:** Accepted · **Date:** 2026-12-18

## Context

Collection runs several times a day over dozens of sources. An agent that browses each site with a
model on every run is slow and costs money each time, gives a different answer from one run to the next,
and fails quietly: a model can return a posting that does not exist. Most sources, meanwhile, hand out
their postings as structured data to whoever asks at the right address.

## Decision

Collection is plain code. A connector per kind of source reads the postings of a company from the
settings of that company, and no model is called while it runs.

A model works when a source is configured, not when it is read. The scout agent finds how a site is
read and writes the settings of its connector; the settings are accepted once the connector, run with
them, returns postings that pass validation. When a connector that worked starts returning nothing, the
scout is run again.

## Consequences

- ✅ Collection costs nearly nothing and the same every day, however many sources are watched.
- ✅ A failure is loud: an HTTP error or a posting that does not fit its schema, never an invented one.
- ✅ A connector is tested against a recorded answer of its source, without network and without a model.
- ⚠️ One connector to write and maintain per kind of source.
- ⚠️ A site with no interface a program may read stays out of reach.
- ⚠️ Settings written by an agent are a claim: nothing is trusted before the connector has run with them.
