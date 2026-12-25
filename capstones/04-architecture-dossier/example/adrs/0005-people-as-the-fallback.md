# ADR 5: People are the fallback when the model provider is down

## Status

Accepted, 4 November 2026

## Context

Exceptions cannot wait for hours. Our provider had 5 incidents longer than 10 minutes in the last six months, by our own monitoring. The
coordinators handled all of this work before, and will still be there.

## Options considered

- **A second model provider on standby.** Shorter gaps. Every prompt has to pass the evals on two models, permanently, and a second contract
  has to cover the data.
- **A smaller open model on our own machines.** Independent of providers. It chose an acceptable action in 68 of 100 cases, and needs GPUs
  that would sit idle.
- **People, through the normal review desk.** Slower, but it already exists and staff know how.

## Decision

We will send work to the review desk after 10 minutes in the queue, and not run a second provider.

## Consequences

One set of prompts to maintain. A long outage at peak means about 300 extra messages an hour for 26 people, so response times return to what
they are today. The monthly drill keeps the path working. All model calls go through one function, so adding a provider later is possible. We
will revisit this if outages exceed 4 hours in any quarter, or if fewer than 18 coordinators remain.
