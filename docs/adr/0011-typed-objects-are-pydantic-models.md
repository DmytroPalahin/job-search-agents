# ADR-0011: Typed objects are pydantic models

**Status:** Accepted · **Date:** 2026-12-18

## Context

The package starts to hold data that arrives from outside: a posting from a source, a watchlist and a
profile from private files, later the answer of a model. Each has a shape, and each must be refused when
it does not fit, with a reason a person can act on. The choice was between dataclasses with checks
written by hand, pydantic everywhere, or dataclasses in the domain with pydantic at its edges only.

The package had no dependency. The SDK of the Claude API depends on pydantic, so it arrives with
extraction whatever is chosen here, and the schema of a structured answer or of a tool is a JSON Schema
that pydantic writes from a class. ty reads a pydantic model under the rules of this repository.

## Decision

Every typed object of the package is a pydantic model, version 2: a posting, a company of the watchlist,
the settings, later the fields of an extraction and the arguments of a tool. pydantic is the first
dependency of the package.

One base class, `Value`, says what they share: an object is frozen once built, and a field it does not
know is refused instead of ignored. The kinds of field are written once beside it (a name, a text, an
address) and are strict: a number is not turned into a name.

## Consequences

- ✅ One way to describe a typed object, in the domain and at its edges.
- ✅ A refusal names the field and the reason, without a check written by hand for each one.
- ✅ The schema a model must fill, or a tool accepts, comes from the same classes.
- ⚠️ The domain imports a library, with a compiled core: the middle of the package is no longer plain
  Python.
- ⚠️ pydantic converts by default (a text into a date, bytes into a text): strictness is asked for where
  a conversion would hide a mistake.
- ⚠️ The type checker sees the fields of a model, not its rules: a test builds an object it expects to
  be refused from a dictionary.
