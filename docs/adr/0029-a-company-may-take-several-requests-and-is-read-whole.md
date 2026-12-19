# ADR-0029: A company may take several requests, and is read whole

**Status:** Accepted · **Date:** 2026-12-19

## Context

The first three sources return every posting of a company, with its text, in one request. Two of the
next three do not ([ADR-0030](0030-three-more-sources-read-without-a-key.md)):

| Source | What one request returns |
| --- | --- |
| SmartRecruiters | a page of the list, a hundred postings at most, **without their text**; the text of a posting is at an address of its own |
| Teamtailor | a page of the feed, a hundred jobs, with their text |
| Recruitee | every offer, with its text |

A posting without its text is no posting for the domain: the text is what a person reads, what the
content hash is made of ([ADR-0014](0014-a-content-hash-of-what-a-person-reads.md)) and what the steps
to come score. For SmartRecruiters the choice was between:

- the list alone: one request for a hundred postings, and nothing to read in them;
- the text of every posting, at every run: one request per posting, at the pace of the client
  ([ADR-0017](0017-one-polite-client-for-every-connector.md)), so a company with six hundred postings
  takes ten minutes;
- the text of the postings that are new: the connector would have to know what the store keeps, which
  the port of a source does not tell it, and a text that changes would go unseen, since the list does
  not say when a posting last changed.

Several requests also bring a question one request did not have: what a company is when the third page
fails, or when the list changes between two pages.

## Decision

A connector may ask several addresses for one company: the pages of a list, and a posting at its own
address. SmartRecruiters is read whole, **the text of every posting at every run**, and a company may
be kept to one country.

| What | How |
| --- | --- |
| The pace | each request is one of the client: the second between two requests to a host, the retries, the time limits |
| A company is read whole or not at all | a page or a posting that cannot be read refuses the company for that run, with the error of that request: a board is never kept by half ([ADR-0020](0020-an-answer-with-one-unreadable-posting-is-refused-whole.md)) |
| A posting that left in between | SmartRecruiters answers `404` at the address of a posting that was withdrawn after the list was read: it is left out, as it is on the site. Any other answer there refuses the company |
| A list that moves while it is read | a posting shown again exactly as it was is kept once; shown again in other words, it refuses the answer, as two postings with one identifier do |
| A source that does not turn its pages | a page that shows nothing the pages before it did not refuses the answer: the reading would not end |
| A count that does not hold | SmartRecruiters says how many postings its list holds. A count that changes between two pages, or that the pages do not reach, refuses the answer: a posting may have slipped between two pages |
| One country | the setting `country` of SmartRecruiters, the code of a country, asks the source for the postings of that country only |

What the pages share is in `hustleops.adapters.sources.reading`: `Reading.ask` for an address whose
status the connector reads itself, and `Pages` for a list read page after page.

## Consequences

- ✅ Every posting has its text, at every source, and a text that changes is seen at the next run.
- ✅ No board is half read: what a run keeps of a company is everything the source showed, or what was
  kept before.
- ⚠️ SmartRecruiters costs one request and one second per posting, at every run. `country` is what
  keeps a large company short. Reading again only what is new or changed needs the store to tell a
  connector what it holds: that is for later, and no interface is promised for it here.
- ⚠️ The more requests a company takes, the more often one of them fails, and one failure refuses the
  company for that run. Each request is asked four times before it does.
- ⚠️ A list that changes while it is read is refused where SmartRecruiters counts, and the next run
  reads it. The feed of Teamtailor gives no count: a job withdrawn while a site of more than a hundred
  jobs is read can hide another one for a run, which then shows as gone, and as back at the next.
- ⚠️ A posting of SmartRecruiters that answers `404` is trusted to have left. An address the source
  changed for every posting would read as an empty board; the warning of a board that shrinks
  ([ADR-0026](0026-a-run-reads-every-company-and-says-what-it-could-not-read.md)) is what points at it.
