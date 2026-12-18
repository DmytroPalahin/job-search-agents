# ADR-0019: A registry of connectors, checked when the watchlist is read

**Status:** Accepted · **Date:** 2026-12-18

## Context

A company of the watchlist names its connector by a word, and gives its settings as keys and texts. As
long as the package had no connector, every word passed. With the first connectors, a mistake in the
word or in a setting has to be found by something, and a person writes this file by hand. The choice was
between:

- finding it at the first run: the connector is looked for when a company is collected, and a setting
  written wrong reaches the source, which answers that it knows no such company;
- entry points: connectors are packages found at installation, and anybody can add one. Nobody asks for
  that today, and what the package can read then depends on what is installed beside it;
- a dictionary in the package, and a check when the file is read.

## Decision

The package keeps a registry, `hustleops.adapters.sources.CONNECTORS`: every connector by its name, in a
mapping that cannot be written to. A connector says two things of itself: its `name`, and its
`settings`, a typed object with the keys a company must give and no other.

`read_watchlist` holds each company to the registry once the file has the shape of a watchlist. A
`connector` the package does not have is refused, with the names of those it has; settings are validated
by the connector the company names: a key that is missing, a key it does not ask for, a value it does
not accept. Each refusal carries the file and the line, like every other mistake of a private file
([ADR-0015](0015-private-files-in-toml-in-conf-local.md)).

The domain learns nothing of this: a `Company` still holds a name, a word and a mapping of texts, and
the check stands in `hustleops.settings`, at the edge. A connector validates the settings again when it
is asked, for a company that was built in code and never read from a file.

A source is added by writing its connector and naming it in the registry.

## Consequences

- ✅ A word written wrong is found when the file is read, with its line, before any source is asked.
- ✅ The tests go through the registry: a connector that is added is held to the promises of the others
  (its four answers, the errors of the domain) without a line of test naming it.
- ✅ A test reads the example watchlist against the registry: the example cannot name a connector, or
  show a setting, that the package does not have.
- ⚠️ Reading a watchlist loads every connector, and the HTTP library with them.
- ⚠️ A connector of somebody else cannot be added without a change to the package. Entry points can
  still fill the same mapping the day somebody asks.
- ⚠️ The settings of a company are validated twice, when the file is read and when the source is asked.
