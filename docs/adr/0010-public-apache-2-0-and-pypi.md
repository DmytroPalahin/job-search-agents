# ADR-0010: A public repository, Apache-2.0, on PyPI from the first working release

**Status:** Accepted · **Date:** 2026-12-18

## Context

The project is meant to be shown: its code, and also the way it is built, issue by issue. A repository
opened late shows a result; one opened at the first commit shows the work. A licence had to be chosen
between MIT and Apache-2.0. A package can be published on PyPI as soon as it has a name, or once it
does something.

## Decision

The repository is public from its first commit. Nothing personal is ever committed: the profile, the
list of companies and the applications are private configuration.

The licence is Apache-2.0: as permissive as MIT, with an explicit grant of patent rights.

The package is published on PyPI from the first release that collects postings, by the *Release*
workflow, which proves its identity to PyPI (Trusted Publishing) instead of storing a token. Until then
a release is a GitHub release, with an attested wheel and source archive.

## Consequences

- ✅ The history, the issues and the pull requests are part of what is shown.
- ✅ An explicit patent grant for whoever uses or contributes code.
- ✅ No empty package on PyPI, and no long-lived token to leak once it is there.
- ⚠️ Every mistake is public from the first day: a secret must never reach a commit, which the hooks and
  push protection watch for.
- ⚠️ The name on PyPI is not held until the first publication.
- ⚠️ A redistributed copy must keep the licence and its notices.
