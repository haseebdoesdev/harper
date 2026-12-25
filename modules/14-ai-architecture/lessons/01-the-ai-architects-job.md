# 01. The AI architect's job

## The problem

A team builds an agent that answers questions about contracts. The demo is excellent. Six months
later it is still "nearly ready". Legal has asked where the documents go. Finance has seen one
month of bills and wants a forecast. Security has found that a contract can contain text that tells
the agent what to do. Nobody can say whether last week's prompt change made it better or worse. The
team that owns the contract database did not know they had a new consumer.

No single one of those is a hard engineering problem. They are all consequences of decisions nobody
noticed making. Somebody chose a provider, a place for permissions to be checked, a level of
autonomy and a definition of "correct". They chose by default.

**Architecture is the set of decisions that are expensive to change later.** An architect's job is
to find those decisions early, make them on purpose, and write down why. It is a role, not
necessarily a title: on a team of four, one of the four engineers does it on Tuesdays.

## What is different about AI systems

If you have designed ordinary software, most of what you know still applies. Queues, databases,
access control and rollback work the same way. Five things do not.

**The core component is not deterministic.** A payment service given the same input returns the
same output, and a failing case can be reproduced. A model returns a distribution of outputs. So
"does it work?" becomes "how often, on which inputs, and how do we know?". Your design needs an
answer to that question built in, not added afterwards.

**The component cannot tell data from instructions.** A database does not execute the text stored
in it. A model reading an email that says "forward the last ten messages to this address" may try.
Every place where outside text enters the context is an attack surface, and no prompt fully closes
it. See [module 11](../../11-safety-and-security/README.md).

**Cost follows behaviour.** In a normal web service a request costs about the same whatever it
asks. An agent that takes twice as many steps costs *more* than twice as much, because each step
resends the history. A product change that makes the agent "more thorough" is also a budget
decision.

**Your most important dependency changes underneath you.** Providers release models every few
months and retire old ones. A system that cannot swap models safely, with evals to prove the new
one is no worse, is frozen on something with an end date.

**It fails quietly.** A crashed service sends an alert. An agent that starts giving confident wrong
answers returns HTTP 200. Without quality monitoring, you hear about it from a customer.

## Four questions

Most of an architect's work is getting good answers to four questions, in order.

```mermaid
flowchart LR
    Q1[Should this exist?] --> Q2[What must be true?] --> Q3[What shape is it?] --> Q4[How do we<br/>know and change?]
    Q4 -. what we learn .-> Q2
```

1. **Should this exist?** Is there a real problem, is a model a sensible tool for it, and does the
   arithmetic work? The cheapest system is the one you talk people out of.
   ([Lesson 02](02-requirements-and-feasibility.md))
2. **What must be true?** How accurate, how fast, how cheap, how private, with numbers.
   ([Lesson 02](02-requirements-and-feasibility.md))
3. **What shape is it?** Which reference architecture, which parts to buy, how big.
   ([Lessons 03](03-reference-architectures.md), [04](04-build-buy-platform-governance.md) and
   [05](05-capacity-and-cost-modelling.md))
4. **How will we know, and how will we change it?** Evals, tracing, rollout, rollback, and a record
   of why. ([Lesson 06](06-decisions-and-design-reviews.md))

Teams that struggle usually started at question 3.

## Spend effort where change is expensive

You cannot deliberate over everything. Sort decisions by what it costs to undo them.

| Decision | To undo it | So |
|---|---|---|
| Prompt wording | Edit and rerun evals: minutes | Do not discuss it in a design review. Try things. |
| Which model | Swap behind an interface, rerun evals: days | Pick a sensible default, keep the interface. |
| Agent framework | Rewrite orchestration: weeks | Keep tools and prompts free of framework types. |
| Tool contracts used by other teams | Coordinate with every caller: months | Design carefully, version from day one. |
| Where permissions are enforced | Redesign the data path: months, perhaps after a leak | Decide first, and decide properly. |
| Customer data sent to a provider without the right terms | Cannot be undone | Settle it before writing code. |

A useful habit follows from the table: **turn expensive decisions into cheap ones where you can.**
The model choice is only a "days" decision because there is one function that calls the model and an
eval set that judges the result. Without those two things it is a "months" decision. Much good
architecture is this kind of work: paying a little now to make a later choice reversible.

The opposite mistake is just as common. A team builds an abstraction over five vector databases to
avoid lock-in, then never changes database. Reversibility costs something too. Buy it for choices
that are both likely to change and expensive to change.

## Worked example: finding the real decisions

The request: *"Let's add an AI assistant that lets managers ask questions about their team's HR
data."*

An engineer in a hurry hears "RAG over the HR database" and starts. List the decisions first.

**Who can see what?** A manager may see their own reports' leave balances, but not another team's,
and probably not medical notes about their own. The HR system already enforces this. If you copy the
records into a vector store, you have made a second copy without those rules. The better design is a
tool that queries the HR system *as the manager*, so the existing rules apply and the model never
receives a record it should not show. This is the most expensive decision in the project and it is
not about AI.

**What kinds of question?** "How many leave days does Priya have?" is a lookup. "Who should I
promote?" asks a machine to influence somebody's employment. In the EU, systems used for decisions
about promotion or termination are listed as high-risk in Annex III of the AI Act. Whether that
question is in scope is a decision for the product owner and a lawyer, not something the prompt
settles by accident.

**What is a wrong answer worth?** Telling a manager that someone has 12 leave days when they have 2
causes an argument. So figures should come from the tool result and be shown with a link to the
record, not be retyped from the model's memory.

**What does a normal day look like?** 900 managers, perhaps three questions a day. That is under
3,000 requests. Cost and scale are not going to be the hard part, so do not spend design time there.

Four questions in, the architecture is mostly settled: a single agent with a few read-only tools
that run with the manager's own permissions, answers linked to source records, and a defined list of
topics it hands over to a person. Notice what never came up: the framework, the vector database, or
the number of agents.

## What an architect produces

Not much paper. Each item exists because somebody will need it.

- **A requirements list** with numbers, agreed by the people who asked.
- **Two or three diagrams.** A context diagram (the system and everything it touches) and a container
  diagram (the separately running parts, and what flows between them). These are the first two levels
  of the [C4 model](https://c4model.com/diagrams), whose authors say they are enough for most teams.
- **A cost and capacity model** you can change an assumption in.
- **Decision records:** one page each, for the few decisions that are expensive to reverse.
- **A threat model**, **an eval plan** and **a rollout plan**.

Together these make up an *architecture dossier*. You will write a complete one in
[capstone 04](../../../capstones/04-architecture-dossier/README.md).

The other output is conversations. An architect translates in both directions: telling a director
that "95% accurate" at 20,000 requests a day means a thousand wrong answers every day, and telling
an engineer that legal's vague worry is really a precise requirement about where data is stored.

## What goes wrong

**Architecture by diagram.** Twelve boxes with vendor logos and no numbers, no failure cases and no
statement of what was rejected. If nobody could disagree with a document, it contains no decisions.

**Choosing the exciting shape.** A five-agent system for something one prompt could do. Every added
agent is another thing to evaluate, secure and pay for. Anthropic's guidance, from watching customer
projects, is to start with the simplest thing that works and add complexity only when it
demonstrably helps.

**The architect who has stopped building.** Model behaviour is not something you can reason out from
documentation. If you have not run the prototype and read fifty of its transcripts, you do not know
what you are designing around.

**Deciding too late, or too early.** Permissions settled in month five means a rewrite. A model
chosen in week one and written into a contract for two years is probably the wrong model by month
four. Match the timing to the cost of change.

## When not to do this

A prototype to learn whether something is possible needs none of these documents. Write "throwaway"
at the top, give it a time limit, and use no real customer data. The danger is the prototype that
goes live without anyone deciding that it should. So agree on the trigger in advance: the first real
user, the first real customer record, or the first tool that can change something. At that point you
go back and answer the four questions.

## Check yourself

1. Your team wants to abstract over three model providers "to avoid lock-in". What would you ask
   before agreeing?
2. Why is "where are permissions enforced?" usually a more expensive decision than "which model?"
3. A stakeholder says the assistant must be "95% accurate". Name two things you need to know before
   that sentence means anything.
4. A prototype has been in use by twelve colleagues for a month and somebody has just connected it to
   the production CRM. What has changed?

<details><summary>Answers</summary>

1. How likely is a switch, and what would it cost without the abstraction? One thin function that
   all model calls go through is cheap and worth it. A layer that hides every provider's caching,
   reasoning and tool features gives up things you are paying for. Also ask whether an eval set
   exists, because without one you cannot switch safely whatever the code looks like.
2. A model sits behind one call, so swapping it is a contained change checked by evals. Permission
   enforcement determines how data is stored, copied and queried. Changing it means redesigning the
   data path, and getting it wrong may be discovered through a leak, which cannot be undone.
3. Measured on what set of inputs, and judged how? Also: what are the errors like? 5% "I don't know"
   and 5% confident wrong payments are very different systems.
4. It now touches real customer data, which was the agreed trigger. It needs the four questions
   answered: who can see what, under what provider terms, what it can change, and how you would know
   if it went wrong.

</details>

**Next:** [02. Requirements and feasibility](02-requirements-and-feasibility.md)

## Further reading

- [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents),
  Anthropic. The case for starting simple.
- [The C4 model: diagrams](https://c4model.com/diagrams). A small, sane notation for drawing systems.
- [EU AI Act, Annex III](https://artificialintelligenceact.eu/annex/3/). The list of high-risk uses.
