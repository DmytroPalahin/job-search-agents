# ADR-0013: A synchronous port for a source

**Status:** Accepted · **Date:** 2026-12-18

## Context

A connector waits for a network. Written with `async`, a run could ask many sources at once; but `async`
does not stay in one place: the port, every connector, the step that calls them, the command line and
their tests all become asynchronous, and the tests need an event loop and a plugin to run in.

A run asks a few dozen companies for one answer each, a few times a day, and a connector keeps to the
limits of its source ([ADR-0007](0007-public-interfaces-first.md)): asking faster is not what is
missing. The code is also meant to be read in one sitting.

## Decision

The port of a source is a plain method: given a company, it returns the postings, and the code that
calls it waits. Collection reads its sources one after the other.

When a run becomes too long, the sources are read in threads behind the same port, and the connectors do
not change. A part that needs an event loop of its own, such as a library for the bot, runs it at the
edge, in its adapter.

## Consequences

- ✅ A connector is a function to read, to debug and to test like any other, without an event loop.
- ✅ No plugin for the tests, and nothing to learn before writing a connector.
- ✅ A slow source delays a run and nothing else: no shared loop to block.
- ⚠️ A run lasts the sum of its requests until threads are added.
- ⚠️ Changing one's mind is expensive: an asynchronous port would rewrite every connector and what calls
  them.
- ⚠️ A library that only speaks `async` needs a bridge in its adapter.
