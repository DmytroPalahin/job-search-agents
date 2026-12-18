# ADR-0001: Record architecture decisions

**Status:** Accepted · **Date:** 2026-12-18

## Context

HustleOps is built to learn and to be read. Its choices (a model provider, a storage, a way to write
agents) are made in conversations, before the code exists, and a conversation is forgotten. The code
later shows what was chosen; it never shows what was refused, nor why.

## Decision

A decision that shapes the project gets a record in `docs/adr/`, written in the pull request that makes
it: a number, a title, a status and a date, then three parts. **Context** is what was true and what was
on the table. **Decision** is what is done. **Consequences** lists what is gained (✅) and what is paid
(⚠️).

A record is not rewritten when the decision changes: a new record supersedes it, and the old one says so
in its status. The [index](README.md) lists them all, and a test keeps the numbers, the titles and the
index in step.

## Consequences

- ✅ A reader finds why the project is built this way, and what was weighed against it.
- ✅ A decision is reviewed like code, in a pull request, before the code that follows it.
- ✅ Changing one's mind leaves a trace: the record that is superseded stays.
- ⚠️ A few minutes more for each decision, and a document to keep honest.
- ⚠️ Records about a design not built yet may be superseded before a line of code is written.
