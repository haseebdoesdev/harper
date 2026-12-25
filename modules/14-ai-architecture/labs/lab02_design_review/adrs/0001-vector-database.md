# ADR 1: Hosted vector database for the knowledge assistant

## Status

Superseded by ADR 3

## Context

The assistant searches 40,000 policy documents, about 600,000 chunks. We already run PostgreSQL 17
for the rest of the product. Search must return in under 200 ms at the 95th percentile.

## Options considered

- A hosted vector database
- pgvector inside the existing PostgreSQL cluster

## Decision

We will use a hosted vector database, because the team had not run pgvector at this size.

## Consequences

Search is fast from day one. We add a second store that must be kept in step with document
permissions held in PostgreSQL, and about $900 a month.
