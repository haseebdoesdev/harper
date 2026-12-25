# ADR 3: Move document search to pgvector

## Status

Accepted

## Context

Supersedes ADR 1. Twice in three months a permission change reached PostgreSQL but not the vector
database, and staff saw documents they should not have. A load test of pgvector on a replica
returned in 85 ms at the 95th percentile with all 600,000 chunks.

## Options considered

- Keep the hosted database and build a reliable permission sync
- pgvector, joining on the permission tables in the same query

## Decision

We will store embeddings in PostgreSQL and filter by permission inside the search query.

## Consequences

Permissions cannot drift, because there is one copy. We save $900 a month. Index builds now compete
with production traffic, so they run on a replica. Above roughly 10 million chunks we would need to
revisit this.
