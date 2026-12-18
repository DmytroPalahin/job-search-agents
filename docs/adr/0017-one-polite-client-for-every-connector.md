# ADR-0017: One polite client for every connector

**Status:** Accepted · **Date:** 2026-12-18

## Context

A connector names itself in its requests, keeps to the limits of the source and stops when it is refused
([ADR-0007](0007-public-interfaces-first.md)). Written in each connector, that promise would be kept
three times in three ways, then six.

The first sources say little about their limits. Greenhouse writes that requests may be rate limited,
without a number. Lever gives a number for applications only, and its `robots.txt` asks for a delay of
one second. Ashby says nothing. None of them asks for a key.

## Decision

One client, `hustleops.adapters.http_client.HttpClient`, shared by the connectors of a run:

| Manner | What the client does |
| --- | --- |
| It says who asks | `User-Agent: hustleops/<version> (+<address of the repository>)`, read from the metadata of the package: the project, never the person who runs it, so no name and no mail address |
| It waits a limited time | 5 seconds to connect, 30 seconds for each piece of the answer |
| It asks again, a few times | at most 3 times more, after 1, 2 and 4 seconds, when no answer came in time, when the connection failed, when the server failed (`5xx`) or when the source said it was asked too often (`429`) |
| It obeys the source | a `Retry-After` is waited for, up to 60 seconds; a source that asks for more is left alone at once, until the next run |
| It does not hurry a host | one second between an answer of a host and the next request to that host |
| It goes where it was sent | a redirect is not followed: it is returned, like every other status, to the connector, which knows what a `404` means at its source |

The client raises two errors of its own, one for a source that does not answer and one for a source that
says it is asked too often; the connector turns them into the errors of the domain.

`robots.txt` is not read. The three first sources are documented addresses, published for programs, and
`robots.txt` is the rule for a program that walks pages. On the day of this decision, the host of
Greenhouse forbids `/embed/` only, the two hosts of Lever allow everything with `Crawl-delay: 1`, and the
host of Ashby has no such file. The client reads it from the day a connector reads the pages of a site.

## Consequences

- ✅ The promise made to the sources is kept in one place, and tested there once.
- ✅ A connector is short: an address, a shape to read, and what a status means at its source.
- ✅ A test gives the client a clock of its own: no test waits, and the waits are asserted to the second.
- ⚠️ A run lasts at least one second per company of the same source, and a source that is down can
  hold it for minutes: four tries of up to 30 seconds each, and the waits between them.
- ⚠️ The numbers are a choice, not a measure: no source publishes a limit to compare them with.
- ⚠️ The address of the repository names the account that hosts it: whoever runs a fork sends that
  address too, until the fork changes its metadata.
- ⚠️ The client is not made for threads: reading the sources in threads
  ([ADR-0013](0013-a-synchronous-port-for-a-source.md)) means one client per thread, or a lock around
  the pauses.
- ⚠️ A connector that reads pages must not be merged before the client reads `robots.txt`.
