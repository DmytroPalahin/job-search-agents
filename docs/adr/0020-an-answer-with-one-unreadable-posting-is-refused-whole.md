# ADR-0020: An answer with one unreadable posting is refused whole

**Status:** Accepted · **Date:** 2026-12-18

## Context

A source answers with the postings of a company, and one of them may be one the connector cannot read:
a key it needs is missing, a value has another type, a posting has no text. Either the source changed
its shape, or a company published something odd. The port promises every posting the source shows at
that moment, and whoever calls it takes a posting that is no longer in the answer for one that has
disappeared. The choice was between:

- leaving the posting out and returning the others: a posting that could not be read then looks like a
  job that was closed, and a change of shape that touches every posting looks like a company that
  closed them all;
- returning the others together with what was refused: the port would return two things, and every
  caller would have to remember the second;
- refusing the answer.

## Decision

An answer is read strictly. A connector declares the keys it reads of a posting and their types; a key
the source adds beside them is ignored, and kept in `raw`. When one posting cannot be read, the
connector raises `UnexpectedAnswerError` and returns nothing for that company. The error says which
posting, by its position in the answer and by its identifier, which key, why, and how many other
problems that posting has.

What a posting must have is what the domain asks of it: an identifier, a title, an address and a text.
Its place and its dates may be missing.

## Consequences

- ✅ No posting is lost without a word, and a posting that could not be read is never taken for one that
  disappeared.
- ✅ A source that changes its shape is seen at the first run, as an error that names the key.
- ⚠️ One odd posting holds back every other posting of its company, until the company corrects it or the
  connector learns to read it. It happens: the site Lever itself gives as an example has a posting
  with no text at all, and its answer is refused.
- ⚠️ If this turns out to be common among the companies people watch, the rule is to be taken again, in
  a new record: the readable postings, with a report of the others that no caller can overlook.
