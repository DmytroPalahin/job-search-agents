# ADR-0012: A package in layers, the domain in the middle

**Status:** Accepted · **Date:** 2026-12-18

## Context

The package printed its version and nothing else. The first milestone brings typed objects, connectors,
a store and a command, and the next ones a model, agents, a bot and a tracker. Where the first module
goes decides where the next fifty go. The choice was between layers (ports and adapters), one folder per
step of the pipeline with its own types and adapters, or flat modules until the package is large enough
to be sorted.

## Decision

Layers, with the imports pointing inward:

- `domain`: the typed objects and the rules between them. No input, no output, and no import of another
  part of the package.
- `ports`: what the domain asks of the outside world: a source, later a model, a store, a notifier, a
  tracker. A port imports the domain only.
- `adapters`: one per system of the outside world, each implementing a port.
- then the agents and their tools, the steps of the pipeline, the settings and the command line, which
  put the rest together.

A port is a `typing.Protocol`: an adapter fits by having the right name and methods, without inheriting
from anything. The doubles the tests give a port (a source that answers from a script) live in `tests/`,
not in the package. A test reads the imports of the domain and of the ports and fails when one of them
points outward.

## Consequences

- ✅ What a posting is can be read and tested without a source, a store or a model.
- ✅ Another source, store or provider is another adapter: the middle does not move.
- ✅ The rule is checked, not remembered: an import that goes the wrong way fails a test.
- ⚠️ A feature is spread over several folders: its type, its port, its adapter and its step.
- ⚠️ Nothing but the type checker and a test says that a class implements a `Protocol`: the class does
  not name it.
- ⚠️ A double kept in `tests/` is not shipped: another project that builds on the package writes its
  own.
