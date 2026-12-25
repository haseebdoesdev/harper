# 1. Requirements

**Status:** approved by operations, finance and IT security, 12 November 2026. **Owner:** head of operations.

## The problem

Corvid Freight arranges road transport for 1,900 shippers. Every day about 2,600 shipments hit an *exception*: a
delay, a refused delivery, a missing document, damage, or a truck that did not turn up. Carriers report these by
email and through a web form. A coordinator reads the message, looks up the shipment, decides, and then rebooks,
informs the customer or opens a claim.

26 coordinators spend an average of 4 minutes on each exception, 173 hours a day in total. At peak, messages wait 50
minutes to be opened, and a third of late deliveries become *failed* deliveries during that wait. The wait, not the
labour, is what customers complain about.

## What we learned from 100 real cases

Taken in arrival order from one Tuesday, and sorted with two senior coordinators.

| Group | Share | What happens today |
|---|---|---|
| Information only ("running 40 minutes late, still inside the slot") | 19% | Read, note, close |
| Standard fix (new slot, resend a document) | 34% | Two or three lookups, one action |
| Needs investigation (missed connection, partial refusal) | 37% | Up to ten lookups, a judgement |
| Unusual (accident, theft, dispute, hazardous goods) | 10% | Phone calls |

The two coordinators chose the same action in 91 of 100 cases. They discussed the other nine and wrote down a rule for
seven of them. Those rules are now part of the operating procedure.

## What it does

- Reads each message into a structured record.
- Closes information-only messages, by rule.
- Investigates the rest and proposes one action from a fixed list: *new slot*, *rebook carrier*, *resend document*,
  *inform customer*, *open claim*, *hand to a person*.
- Carries out the action itself when it is on the automatic list and inside the limits. Otherwise a coordinator
  decides, with the evidence laid out.

## What it does not do

- Change a delivery address. People only, and by phone to the number on file.
- Handle hazardous goods, theft, injury or legal threats. These go straight to a person.
- Negotiate prices, or talk to carriers in free text.

## Requirements

| Id | Requirement | Target | What enforces or checks it |
|---|---|---|---|
| R1 | Close exceptions without a coordinator | at least 35% | Measured weekly |
| R2 | Automatic actions are right | at most 0.5% wrong | Release gate; sampled in production |
| R3 | Read what the carrier reported | at least 97% of fields correct | Release gate |
| R4 | A proposal is ready quickly | within 3 minutes for 95% | Alert |
| R5 | Text from outside cannot cause an action | never, across the attack set | The reader has no tools |
| R6 | Spending without a person is limited | never above $150 for one shipment | The action service rejects it |
| R7 | Work continues when the provider is down | review desk within 10 minutes | Queue timeout; tested monthly |

### Where 0.5% comes from

An automatic close saves 4 minutes, about $2 at $30 an hour. A wrong action (a truck sent for nothing, an angry
customer) costs about $120, from last year's claims. So automation breaks even at 2 / 120 = 1.7% wrong. We set the
target at under a third of that, because the $120 leaves out customers who quietly go elsewhere.

## Is it worth it?

| Per month | |
|---|---|
| 35% closed automatically, 4 minutes each | +$54,600 |
| 50% assisted, 2.5 minutes saved each | +$48,750 |
| Wrong actions at 0.5% | −$16,380 |
| Models | −$7,780 |
| One and a half engineers | −$22,500 |
| **Net** | **+$56,690** |

At 1% wrong the net falls to about $40,300, and at 2.2% it reaches zero. Automatic closing on its own stops paying at 1.7%.
Coordinators will not be let go. The time goes to the 10% of unusual cases and the 50-minute wait.

## Compliance

- Messages contain names and phone numbers of drivers and recipients. The provider contract covers processing and
  retention. Transcripts are stored without contact fields.
- No decision is made about a person: the system decides about shipments. Counsel confirmed on 5 November 2026 that this
  use is not on the EU high-risk list. Rating individual drivers would need a new assessment, and is out of scope.
