# ADR 2: Separate reading, investigating and acting

## Status

Accepted, 21 October 2026. Replaces ADR 1.

## Context

In the security review, 11 of 80 attack messages made the single agent take an action its author wanted. One moved a load to another
address. A stricter prompt brought that down to 3 of 80. For stolen freight, 3 of 80 is not a pass.

## Options considered

- **A stricter prompt and a filter for suspicious messages.** Cheapest. Lowers the rate but gives no guarantee, and the attacker can try
  again.
- **A person approves every action.** Safe, but removes the 35% that pays for the project.
- **Split it.** A reader without tools returns codes, ids and times. An investigator sees company data but no outside text. A service made
  of ordinary code carries out actions within limits.

## Decision

We will split the system into a reader, an investigator and an action service. No component that runs a model may have more than one of:
outside text, private data, the ability to act.

## Consequences

Attack messages now cause no actions: 0 of 80. The investigator cannot see details that fit no code, so about 6% of cases go to a person
who would not otherwise be needed. There are three things to deploy and not one. Any new field in the reader's record must be an
enumeration, an id or a time. We will revisit this if more than 10% of cases are handed over for that reason.
