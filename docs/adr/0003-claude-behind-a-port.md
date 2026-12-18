# ADR-0003: Claude behind a port

**Status:** Accepted · **Date:** 2026-12-18

## Context

Two steps need a model: extraction, which fills a schema from the text of a posting, and the agents,
which call tools until they answer. The choice was between the Claude API, another hosted provider, a
model run locally, or a library that hides several providers behind one interface. The project needs
reliable tool use and structured answers, wants to learn one API well, and must be able to change
provider without rewriting the pipeline. Its tests must run without network.

## Decision

The Claude API, through its official SDK, behind a port the project owns. The pipeline knows two
abilities: a model that answers with a given schema, and a model that may call given tools. One adapter
turns them into calls of the Claude API. Which model serves which step is configuration, chosen with
the evaluation set: a small model where it is enough, a larger one where it is not.

The tests give the port a model that answers from a script.

## Consequences

- ✅ Another provider is another adapter: the pipeline and the agents do not change.
- ✅ The tests are fast, free and give the same result every time.
- ✅ The cost of a step is tuned in configuration, with figures from the evaluation set.
- ⚠️ A port shows what providers have in common: a feature of one provider has to be designed into it or
  left unused.
- ⚠️ One provider: when it is down, extraction and matching wait. Collection goes on.
- ⚠️ Every call is paid for: the daily budget is part of the design, not an option.
