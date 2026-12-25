# ADR 2: Let the support agent issue refunds

## Status

Proposed

## Context

Refund requests are 18% of the 20,000 support conversations we handle each day. A person approves
every refund today and customers wait a median of 9 hours. Three quarters of refunds are under $50.

## Options considered

- Keep human approval for every refund
- The agent issues all refunds directly through the payments API

## Decision

We will give the agent the payments API key and let it issue refunds of any size. The system prompt
tells the model to refund only orders that qualify under the policy.

## Consequences

Customers get refunds in seconds. The support team is freed for harder cases. The agent reads
customer emails and order notes to decide whether a refund qualifies.
