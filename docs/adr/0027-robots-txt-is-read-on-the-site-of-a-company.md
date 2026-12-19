# ADR-0027: robots.txt is read on the site of a company

**Status:** Accepted · **Date:** 2026-12-19

## Context

The client of the connectors does not read `robots.txt`
([ADR-0017](0017-one-polite-client-for-every-connector.md)). The first three sources are read on a host
the source documents for programs, and that record leaves the file for the day a connector reads the
pages of a site.

Two of the next sources are read on the site of each company. Recruitee documents
`https://<site>/api/offers/` and Teamtailor `https://<site>/jobs.rss`, where `<site>` is the career site
of the company, under a name of the source or under a domain of the company. Neither address is a page,
and both are documented. But the host is a site, its `robots.txt` is the rule of that house, and each
company is a host of its own: a file read once for the source says nothing of the next company.

The third, SmartRecruiters, is read on a host of the source, as the first three are. Its documentation
says the Posting API is open without authentication, by design. Its `robots.txt` says something else.

On the day of this decision the files said:

| Host | What its `robots.txt` says |
| --- | --- |
| The career site of Teamtailor itself | forbids `/app/`, `/messages/`, `/messenger/`, `/facebook/tab/` and `/jobs/internal/` to everybody: `/jobs.rss` is allowed. It carries `Content-Signal: search=yes, ai-train=no, ai-input=yes` |
| The career site of Recruitee itself | forbids `/v/` to everybody: `/api/offers/` is allowed |
| `api.smartrecruiters.com` | forbids every path to everybody, and allows `/v1/companies/` to one crawler it names, `LinkedInBot` |
| The hosts of Greenhouse, Lever and Ashby | what ADR-0017 recorded: nothing that touches the addresses that are read |

The choice was between:

- reading the file on every host: one rule for six sources, by which SmartRecruiters is not read at
  all, on the word of a file whose host publishes the address for programs;
- reading it on no host yet, since no connector walks pages: the rule of a company's own site is then
  never looked at;
- reading it where a connector asks the site of a company, and asking a host a source documents for
  programs as before.

## Decision

The client reads the `robots.txt` of a host before it asks an address **on the site of a company**, and
does not ask an address the file forbids. A connector says that its source is read that way
(`on_a_site`); a host a source documents for programs is asked as before, without the file.

| What | How |
| --- | --- |
| When it is read | before the first address asked on a site, once for a run and for a site: its scheme, its host and its port |
| How it is read | by [RFC 9309](https://www.rfc-editor.org/rfc/rfc9309): the groups that name `hustleops`, and those of `*` when none does; the longest rule that matches a path decides, and `Allow` wins when two are as long; `*` is any characters and a `$` at the end is the end of the path; a path no rule matches is allowed |
| A site without the file | is asked: a `4xx`, an empty file or a page in its place hold no rule |
| A file that moved | is read where it moved to, five times at most, and counts as missing after that. It is the one address the client follows |
| A site that does not answer for its file | is asked nothing else in that run: rules nobody could read may forbid everything |
| `Crawl-delay` | is kept as the pause of that host when it is longer than the second of the client, up to a minute; a site that asks for more is left alone |
| What a connector gets | `NotAllowedError` from the client, which becomes `SourceRefusedError`: the site said no before the question |

The reader is a module of the package, `hustleops.adapters.robots`. The standard library has one,
`urllib.robotparser`: it keeps the first rule that matches where the standard asks for the longest, and
reads `*` and `$` as plain characters, so it can read a file as allowing what it forbids. The standard is
short enough to be read as it is written, and no dependency is added.

SmartRecruiters is read on the host of its API, as it documents, and the `robots.txt` of that host is
not read. This record says what the file holds so that nobody finds it later as a surprise.

## Consequences

- ✅ The rule of each career site is obeyed, company by company, before anything else is asked of it.
- ✅ The career sites of large companies, which come later
  ([ADR-0007](0007-public-interfaces-first.md)), find a client that already reads the file.
- ✅ No dependency is added, and the reader is tested rule by rule against the standard.
- ⚠️ One more request and one more second for each company that is read on its site, at every run.
- ⚠️ A site whose file cannot be read is not read at all in that run, though its postings may be open.
- ⚠️ The file of a documented host is not read. `api.smartrecruiters.com` closes itself to every robot but
  one in its file, and is read because its documentation opens the address to programs. A connector is
  removed the day its source says otherwise ([ADR-0007](0007-public-interfaces-first.md)).
- ⚠️ A line outside the standard is not acted on, `Content-Signal` among them. The file of Teamtailor
  allows a posting to be given to a model as input and forbids training on it: that is to be read
  again on the day a posting reaches a model.
- ⚠️ The reader is code of the project to keep right, where the standard library offered one.
