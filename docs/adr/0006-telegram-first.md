# ADR-0006: Telegram first, a dashboard later

**Status:** Accepted · **Date:** 2026-12-18

## Context

A posting that fits must reach a person quickly, on a phone, and the answer must come back: interested,
skip or applied. The choice was between an email digest, a bot in a messenger, and a web dashboard. A
dashboard needs accounts, hosting and a front end: a project of its own, before the first posting is
delivered. A Telegram bot is free, pushes a notification, and a message can carry buttons.

## Decision

A Telegram bot is the first interface, and for a time the only one: one message per posting, with its
score, its reasons, a link and three buttons. The bot answers the account of its owner and ignores every
other. Delivery sits behind a port, so that a second channel is an adapter. A web dashboard comes as a
later milestone and reads the same store.

## Consequences

- ✅ The whole loop (send, decide, learn from the decision) works without a line of front end.
- ✅ A posting arrives within seconds of being scored, where it will be read.
- ✅ A decision costs one tap, so decisions get made, and they are the evaluation set.
- ⚠️ The project depends on a messenger it does not control, and on its API.
- ⚠️ A chat is a poor place to browse, filter or compare: that is what the dashboard is for.
- ⚠️ The token of the bot is one more secret to protect.
