# ADR-0004: An agent loop written by hand, then LangGraph

**Status:** Accepted · **Date:** 2026-12-18

## Context

The project exists to learn how agents work, from the first call to production. A framework hides the
part worth learning: the list of messages, the calls of tools, when to stop, what to do when a tool
fails. A framework also brings what a loop written in an afternoon does not have (saved state, graphs of
steps, a person in the loop) and is what many teams use.

## Decision

Two implementations, in this order.

First, a loop written by hand: messages, a call of the model, the tools it asks for, their results,
until it answers; with a limit of steps, of tokens and of time. The tools are served by an MCP server of
the project.

Then the same agents on LangGraph, behind the same interface, run on the same evaluation set. Quality,
cost, latency, the amount of code and what was hard are compared, and a new record names the
implementation that stays the default.

## Consequences

- ✅ Every step of an agent is code of the project: it can be read, debugged and tested without a model.
- ✅ The choice of a framework rests on figures from the same postings, not on taste.
- ✅ The tools are reachable by any MCP client, not only by the agents of the project.
- ⚠️ Two implementations to keep working until the comparison is made.
- ⚠️ The loop written by hand repeats work a framework has done: it stays small on purpose.
- ⚠️ MCP puts a process and a protocol between an agent and its tools.
