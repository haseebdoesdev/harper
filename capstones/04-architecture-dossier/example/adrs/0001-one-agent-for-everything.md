# ADR 1: One agent reads messages, investigates and acts

## Status

Superseded by ADR 2

## Context

The first prototype, built in two weeks in September 2026, gave a single agent the carrier's message and 14 tools, including the ones
that book trucks. It chose an acceptable action in 86 of 100 cases.

## Options considered

- One agent with every tool
- A fixed workflow with a model call at each step

## Decision

We will use one agent with every tool, because the investigation cannot be drawn as a flowchart.

## Consequences

Simple to build, and one transcript per case. The agent reads outsiders' text while holding tools that spend money. We will revisit
this after the security review, before any real action is taken.
