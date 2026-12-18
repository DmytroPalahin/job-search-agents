# ADR-0016: httpx2 speaks HTTP

**Status:** Accepted · **Date:** 2026-12-18

## Context

The connectors are the first code of the package that asks a network. What they need is small: a `GET`,
a time limit for each phase of a request, and a way to answer from a script in the tests. The choice was
between:

- the standard library (`urllib.request`): no dependency, and the time limits, the redirects, the
  connections kept open and the double for the tests to write by hand;
- `requests`: the library everybody knows, without types of its own, and with another library to keep
  the tests off the network;
- `httpx`: typed, a time limit per phase, a transport that can be replaced; still 0.x after seven years
  (0.29.0 in November 2026), and released rarely;
- `httpx2`: the fork of `httpx` 0.28.1 that Pydantic maintains since May 2026 under a new name, with the
  same public API, a 2.x it declares stable and a release most weeks. The SDK of Anthropic depends on it
  since its version 2.

## Decision

`httpx2`, from 2.18, used without `await` ([ADR-0013](0013-a-synchronous-port-for-a-source.md)).

One module imports it, `hustleops.adapters.http_client`: a connector gets an answer or an error of that
module, never an object or an error of the library. The tests give the client `httpx2.MockTransport` in
place of the network.

## Consequences

- ✅ A time limit per phase, typed signatures, and tests that need no network and no other library.
- ✅ One HTTP library in the lock when the agents arrive: the SDK that speaks to Claude
  ([ADR-0003](0003-claude-behind-a-port.md)) brings the same one.
- ✅ Its maintainer is the one of pydantic, which the package already depends on
  ([ADR-0011](0011-typed-objects-are-pydantic-models.md)).
- ✅ Another library would be the matter of one module.
- ⚠️ Six more packages are installed with it: `httpx2`, `httpcore2`, `h11`, `anyio`, `idna` and
  `truststore`.
- ⚠️ The certificate of a source is checked against those of the operating system (`truststore`), not
  against a list shipped with the package: a container image without certificates reaches no source.
- ⚠️ The name is seven months old, and a library written for `httpx` does not accept its objects.
