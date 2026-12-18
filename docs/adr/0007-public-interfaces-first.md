# ADR-0007: Public interfaces first

**Status:** Accepted · **Date:** 2026-12-18

## Context

Sources differ in how they let themselves be read. Several applicant tracking systems publish the
postings of each company at a documented JSON address. A job board calls an interface of its own from
its pages. The public employment service has an API with a key. The career site of a large company is a
case of its own. LinkedIn forbids automated reading in its terms and closes the accounts that do it.

## Decision

The sources are added in this order: the applicant tracking systems with a public API; Welcome to the
Jungle; the API of France Travail; the career sites of large companies, each configured by the scout
agent; then the job alerts received by email, which is how a posting of LinkedIn is seen.

Three things are never done: reading a site whose terms forbid it, getting past a login or a CAPTCHA,
and sending an application. A connector names itself in its requests, keeps to the limits of the source
and stops when it is refused.

## Consequences

- ✅ The first connectors are stable and documented, and each one covers many companies.
- ✅ No account is put at risk, and nothing the program does has to be hidden.
- ✅ The agent arrives where it is needed, on the sites no rule can read, once the pipeline works.
- ⚠️ A posting published on LinkedIn alone is seen late, through an alert, or not at all.
- ⚠️ Each large career site is its own work, and may change without notice.
- ⚠️ A source may change its terms: a connector that worked may have to be removed.
