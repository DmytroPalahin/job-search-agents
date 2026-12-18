# ADR-0014: A content hash of what a person reads

**Status:** Accepted · **Date:** 2026-12-18

## Context

The steps that call a model run on new and changed postings only, so "changed" has a price. A source
answers with more than the posting: a date of update that moves when nothing else did, counters,
internal fields. The choice was between a hash of the whole answer as it came, a hash of the title and
the text alone, or a hash of the fields a person reads.

## Decision

The content hash of a posting is the SHA-256 of five fields, as the source wrote them: the company, the
title, the place, the address and the text. They are written as JSON in one fixed way (sorted keys, no
space, UTF-8) before they are hashed, so that a stored hash is found again by a later version.

The dates and the answer as it came are stored with the posting and stay out of the hash. So does what
identifies it: the source and its identifier say which posting it is, the hash says whether it changed.

## Consequences

- ✅ The noise of a source costs nothing: a posting whose date alone moved is not read again by a model.
- ✅ A change of the place or of the address is seen, not only one of the text.
- ✅ The hash is computed from the typed posting: the same rule for every source.
- ⚠️ What a source says outside these fields (a salary given apart from the text) can change unseen,
  until it becomes a field of the posting.
- ⚠️ Adding a field to the five, or writing them otherwise, changes every hash: each stored posting then
  looks changed once, and is read again once. A test holds the hash of a known posting.
- ⚠️ A connector must give stable values: an address with a tracking parameter that moves makes a
  posting new at every run.
