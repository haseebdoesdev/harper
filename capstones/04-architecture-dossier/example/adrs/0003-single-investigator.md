# ADR 3: A single investigating agent with at most 12 steps

## Status

Accepted, 28 October 2026

## Context

37% of exceptions need up to ten lookups, and each depends on the last. We tried three shapes on the same 100 cases.

| Shape | Acceptable action | Cost per case |
|---|---|---|
| Fixed workflow of 4 lookups | 71 | $0.03 |
| One agent, 9 read-only tools | 89 | $0.12 |
| Lead with 3 specialists | 90 | $0.47 |

## Options considered

- **Fixed workflow.** Cheap and predictable. Fails on the investigation group, where the value is.
- **One agent.** 18 more cases right than the workflow, for 9 cents each.
- **Lead with specialists.** One more case right, which is noise, at four times the cost.

## Decision

We will use one agent with read-only tools, stopped by code after 12 steps, which then hands over what it found.

## Consequences

One prompt and one transcript to maintain. Cost depends on the number of steps, and the budget breaks at an average of 9, so we watch that
number. We will revisit this if more than 5% of runs reach the limit, or when a cheaper model passes E2 and E3.
