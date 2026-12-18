# Security Policy

## Scope

HustleOps runs on the machine of its user, with that user's tokens, and reads text written by strangers:

- **the package** (`src/hustleops`): it will hold the tokens of a model provider, of a bot and of a
  tracker, and it reads job postings, which are untrusted text given to a model;
- **GitHub Actions workflows** and **build tooling** (`tools/`, `Makefile`);
- **the files of a release**: the wheel and the source archive.

A posting that makes an agent leak a token, call a tool it should not or write where it should not, a
secret that reaches a log or a commit, a request sent to an address a posting chose, or a weakness in a
workflow are all worth reporting.

## Supported versions

Only the latest release and the `main` branch are maintained.

## Reporting a vulnerability

Please do **not** open a public issue. Use GitHub's private reporting instead:
[Report a vulnerability](https://github.com/DmytroPalahin/job-search-agents/security/advisories/new).

You will get an answer within a week. Once the fix is released, you will be credited in the advisory and in
the changelog, unless you prefer otherwise.

## Verifying a release

The wheel and the source archive of a release are built by the *Release* workflow from the tagged commit,
and each one carries a signed build-provenance attestation. For a downloaded file:

```bash
gh attestation verify hustleops-<version>-py3-none-any.whl --repo DmytroPalahin/job-search-agents
```

## How the repository is protected

- `main` only changes through a pull request whose checks passed, with signed commits; a release tag is
  never moved or deleted. Nobody pushes to `main` directly; the owner alone can merge a pull request
  before its checks pass.
- Every GitHub Action is pinned to a commit hash, the token of a workflow run is read-only unless a job
  asks for more, and a release is published only after the checks passed on the tagged commit.
- Secret scanning and push protection are on, and Dependabot proposes the security updates.
- The repository stores no secret and no personal data: a profile, a list of companies and the tokens of
  the agents stay on the machine that runs them.

[CONTRIBUTING.md](CONTRIBUTING.md#-branch-and-tag-rules) describes the rules and the
[settings](CONTRIBUTING.md#-security-settings).
