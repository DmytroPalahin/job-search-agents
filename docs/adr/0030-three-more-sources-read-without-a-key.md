# ADR-0030: Three more sources, read without a key

**Status:** Accepted · **Date:** 2026-12-19

## Context

SmartRecruiters, Recruitee and Teamtailor are the applicant tracking systems that come after the first
three ([ADR-0007](0007-public-interfaces-first.md)). Each documents something a program may read
without a key, and none of the three looks like the first three, nor like the other two. On the day of
this decision:

| Source | What it documents without a key | What it does not give that way |
| --- | --- | --- |
| SmartRecruiters | the [Posting API](https://developers.smartrecruiters.com/docs/posting-api), on a host of the source: the list of the postings of a company, then each posting | the texts in the list ([ADR-0029](0029-a-company-may-take-several-requests-and-is-read-whole.md)); an error for a company it does not know |
| Recruitee | the [Careers Site API](https://docs.recruitee.com/reference/offers), on the career site of each company: every offer with its text | anything, from **10 February 2027**: its documentation says that every call then needs a token only the company can make, and is answered `401` without it |
| Teamtailor | the [RSS feed](https://support.teamtailor.com/en/articles/11171756-rss-feed-how-to-guide) of the career site of each company: every job with its text, a hundred per page | JSON: its API asks for a key of the company |

Three questions followed:

- **Recruitee closes in less than two months.** Write the connector for the time it works, or not at
  all.
- **SmartRecruiters does not say that it does not know a company.** An identifier nobody has is
  answered `200` with an empty list, exactly as a company without postings is.
- **Two of the three are read on the site of the company**, which may be under a name of the source
  (`acme.recruitee.com`) or under a domain of the company (`careers.acme.example`). The name alone does
  not find the second.

## Decision

The three are read, each through what it documents.

| Connector | Asks | Settings of a company |
| --- | --- | --- |
| `smartrecruiters` | `GET https://api.smartrecruiters.com/v1/companies/<company>/postings`, then `…/postings/<id>` for each | `company`: its identifier, the last part of the address of its career page; `country`: the code of a country, left out to read every posting |
| `recruitee` | `GET https://<site>/api/offers/` | `site`: the host of its career site |
| `teamtailor` | `GET https://<site>/jobs.rss`, a hundred jobs per page | `site`: the host of its career site |

- **A site is named by its host**, and by nothing else: letters, digits, hyphens and dots, as
  `acme.teamtailor.com`. The connector writes `https://` before it and the path after it. A value with
  a scheme, a path, a port, a login, or the number of a machine is refused when the watchlist is read:
  nothing a watchlist holds can send the client to another address than the one the source documents,
  and nothing is asked without TLS. The `robots.txt` of that host is read first
  ([ADR-0027](0027-robots-txt-is-read-on-the-site-of-a-company.md)).
- **An identifier SmartRecruiters does not know reads as an empty board**: no posting, and no error.
  The connector cannot tell the two apart, and the example watchlist and the README say so: a company
  that shows nothing there may be a name written wrong.
- **Recruitee is read while it is open.** From 10 February 2027 a company read there is reported as
  refused, by its name, at every run (`SourceRefusedError`, `401`). The connector is then read another
  way, through what a company still publishes without a token, or removed, in a record of its own.
- **Teamtailor is read through its feed**, as XML ([ADR-0028](0028-defusedxml-reads-the-xml-of-a-source.md)).
  A posting is kept as JSON like every other: an item of the feed becomes an object, each of its
  elements under its name.

## Consequences

- ✅ Six sources are read, each through an address its owner documents for programs, and none with a
  key.
- ✅ A company on its own domain is found the same way as one under the name of the source.
- ✅ A watchlist cannot aim the client: the host is the only part of an address it writes.
- ⚠️ The connector of Recruitee has less than two months to live as it is. Until its record is written, the run
  itself is what says that the source closed.
- ⚠️ A wrong identifier at SmartRecruiters is silent. A run shows `0` for the company, forever, and
  only a person who knows that the company is hiring notices.
- ⚠️ A host is all the watchlist checks: a `site` that is the career site of another product, or of
  nobody, is found at the first run, by a `404` or by an answer in another shape.
- ⚠️ A feed holds text and nothing else: a number or a date of Teamtailor is kept as it was written,
  and `updated_at` is not known for its postings, nor for those of SmartRecruiters.
