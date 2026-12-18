# ADR-0009: A server with Docker Compose

**Status:** Accepted · **Date:** 2026-12-18

## Context

The agents must run all day on a schedule, with a database, for the price of a coffee a month, and
operating them is part of what the project is for: deploying, backing up, being alerted. A laptop is not
always on. Scheduled workflows of GitHub have no database and are paused when a repository is quiet.
Functions with a hosted database have more moving parts than the project needs. Kubernetes is built for
problems it does not have.

## Decision

One small virtual server and Docker Compose: the application, PostgreSQL and a scheduler, in one file.
CI builds the image of a release, and the release deploys it. The secrets live in the environment of the
server. The database is backed up every night to another place, and a restore is rehearsed. A run that
fails, a source that returns nothing for days and a daily budget that is reached each raise an alert in
the bot.

## Consequences

- ✅ The whole system is one file that runs the same way on a laptop and on the server.
- ✅ A low and fixed cost, whatever the number of runs.
- ✅ Real operations to practise: a deployment, a backup, a restore, an upgrade, an alert.
- ⚠️ One machine: when it stops, everything stops. Postings can wait a few hours.
- ⚠️ A server to secure and keep up to date.
- ⚠️ The database shares the disk of the application: the backup is not optional.
