# ADR-0028: defusedxml reads the XML of a source

**Status:** Accepted · **Date:** 2026-12-19

## Context

Every source so far answers with JSON. Teamtailor does not: what its career sites publish without a key
is an RSS feed ([ADR-0030](0030-three-more-sources-read-without-a-key.md)), and a feed is XML.

XML can carry a document type, and with it entities of its own: a name that stands for a file of the
machine that reads, for an address to fetch, or for a text that grows a thousand times each time it is
used. The feed is text nobody of the project wrote, on a host a watchlist names. The reader decides
what such a text may do.

The choice was between:

- the standard library (`xml.etree.ElementTree`): no dependency. Its documentation warns about data
  that cannot be trusted, what it resists depends on the version of Expat the interpreter was built
  with, and the lint rule against it (Ruff `S314`) would need an exception the project does not write;
- `defusedxml`: the parsers of the standard library, wrapped so that a document type, an entity or an
  outside reference raises instead of being followed. Pure Python, no dependency of its own, the
  licence of Python. Its last release, 0.7.1, is from March 2021; a 0.8.0 has been a release candidate
  since September 2023;
- `lxml`: complete and fast, a compiled library to install on every platform, to be configured before
  it is safe, for one feed;
- a library that reads feeds (`feedparser`): it reads whatever looks like a feed and repairs what does
  not, where an answer is read strictly here
  ([ADR-0020](0020-an-answer-with-one-unreadable-posting-is-refused-whole.md)).

## Decision

`defusedxml`, from 0.7.1.

One module of the package imports it, `hustleops.adapters.sources.reading`: `Reading.feed` asks an
address and returns the answer read as XML, with a document type forbidden. A feed that has one is not
read, and the error says so; a body that is not XML is an answer in another shape, as a body that is
not JSON is. What a connector gets is an element of the standard library.

## Consequences

- ✅ A feed cannot make the reader open a file, ask an address or fill the memory, on any Python the
  package supports: it is refused before any of it happens, and a test shows each case.
- ✅ One small package in the lock, without a dependency of its own, and no exception to a lint rule.
- ✅ Nothing to learn: the tree is the one of the standard library, and another reader would be the
  matter of one module.
- ⚠️ Its last release is more than five years old. It is a thin layer over the standard library, and the tests
  run on every supported Python with each warning as an error: a Python it does not follow fails CI
  before a release.
- ⚠️ A feed that declares a document type is refused whole, a harmless one too. The feed of a career
  site of Teamtailor has none.
