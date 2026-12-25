# 6. Rollout plan

| Stage | Traffic | Length | Must pass to move on | To undo |
|---|---|---|---|---|
| Shadow | 0% acted on | 2 weeks | E1, E2, E4, E6 | Nothing to undo |
| Proposals only, one depot | 10% | 2 weeks | E1, E2, E4, E5 | Turn off the depot flag |
| Automatic actions, one depot | 25% | 3 weeks | E2, E3, E4, E6 | Turn off automatic actions |
| Half of depots | 50% | 3 weeks | E2, E3, E5 | Flags per depot |
| All depots | 100% | | E2, E3, E5 | Flags per depot |

Venlo, the largest depot, goes first. It handles a quarter of all exceptions, its team helped to design the screen, and its manager
asked for it. In the second stage, proposals cover the part of its traffic that arrives during the day shift.

**Shadow** runs on all real messages and records proposals without showing them. Coordinators work as usual, which gives an unbiased
comparison: what would the system have done, and what did they do?

**Automatic actions** start with the two that cannot cost anything: *resend document* and *inform customer*. *New slot* follows after a
week, and *rebook carrier* only at the 50% stage.

## Who decides

The head of operations approves each stage, with the eval results in front of them. The security lead can veto on E4 or E6. Nobody can
waive a failed gate without writing a decision record.

## Undoing it

All flags are on the review desk and take effect within a minute. We practise once in each stage, at a quiet hour: turn it off, watch the
work arrive at coordinators as ordinary messages, turn it on again. A rollback nobody has tried is a hope.

## People

Two half-day sessions per depot. Coordinators learn to read the evidence and to overrule a proposal in one click with a reason. Those
reasons are the best source of new eval cases.

## Afterwards

| When | What |
|---|---|
| Two weeks after 100% | Compare measured cost, steps and automation with document 3, and correct the model |
| Every quarter | Review the automatic list, the limits and the threat model |
| When the provider announces a new or retiring model | Run all evals on the replacement in shadow before switching |
