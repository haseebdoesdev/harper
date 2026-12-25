# ADR 4: Limits live in the action service

## Status

Accepted, 28 October 2026

## Context

Finance requires that no more than $150 is spent on a shipment without a person, and never twice for the same problem. In the prototype
the $150 rule was in the prompt. In 1,000 replayed cases the agent broke it 4 times, each time with a convincing explanation.

## Options considered

- Keep the rule in the prompt, and check a sample afterwards
- Add checks to every tool
- One service that all actions must pass through, whoever proposes them

## Decision

We will put every rule about money, repetition and permitted actions in a single service without a model. Coordinators' actions pass through
it too, with higher limits.

## Consequences

The rules are ordinary code with unit tests, and finance can read them. One place to audit. The service is now critical: if it is down,
nothing happens automatically, and coordinators use the TMS directly. We will revisit the $150 limit after three months of data.
