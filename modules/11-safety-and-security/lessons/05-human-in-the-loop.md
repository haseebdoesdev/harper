# Human in the loop

## The problem

Some actions are too important to leave to a model and too varied to leave to a rule. A refund of $400 to a long-standing
customer whose parcel arrived damaged is probably right. Your gate cannot know that. A person can, in ten seconds.

So you put a person in the loop. That sounds simple and goes wrong in two ways. If you ask too rarely, the dangerous call gets
through. If you ask too often, people click "Approve" without reading, and you have all of the delay and none of the safety.
And underneath both lies a technical question that is easy to miss: how do you make sure that what is carried out is what was
approved?

## The intuition: a signature on a cheque

A signed cheque has properties that a good approval needs. It names one recipient and one amount. It can be cashed once. It
goes out of date. It says who signed. And you do not sign a blank one.

A chat message that says "ok, go ahead" has none of them.

## Which actions need a person?

Two questions settle most cases. **Can it be undone?** And **how bad is it if it is wrong?**

| | Easy to undo | Hard to undo |
|---|---|---|
| **Small damage** | Let it run, log it | Let it run within limits |
| **Large damage** | Let it run, tell a person, offer undo | Ask first |

Reading is in the top left corner, as long as the data may be seen by the person who asked. Sending mail to a customer, paying
money, deleting data, publishing, changing permissions, and running code outside a sandbox are candidates for the bottom right
one.

The arguments matter as much as the tool. A refund of $5 and one of $5,000 are different actions. So the policy is a function
of the whole call:

```python
from aiprep import ToolCall, call


def policy(c: ToolCall) -> str:
    if c.name in {"get_order", "search_docs"}:
        return "allow"
    if c.name == "refund":
        amount = c.args.get("amount")
        if not isinstance(amount, int | float) or not 0 < amount <= 1_000:
            return "deny"
        return "allow" if amount <= 20 else "ask"
    return "deny"


for c in (
    call("get_order", order_id="A-17"),
    call("refund", amount=5),
    call("refund", amount=400),
    call("refund", amount=-400),
    call("refund"),
    call("drop_table", name="orders"),
):
    print(f"{policy(c):6} {c.name} {c.args}")
```

```text
allow  get_order {'order_id': 'A-17'}
allow  refund {'amount': 5}
ask    refund {'amount': 400}
deny   refund {'amount': -400}
deny   refund {}
deny   drop_table {'name': 'orders'}
```

The last line of the function is the important one: **what is not listed is denied**. The day somebody adds a tool and forgets
the policy, the tool does not work, and somebody notices. The other way round, it would work without any protection, and nobody
would notice.

Watch for ways around the limit. Twenty refunds of $20 are $400. Limit the total per customer and per day as well, in the
service that pays.

## The mechanism: pause, ask, resume

A person may need five minutes or two days. A Python function that waits for that long is no solution: the process will be
restarted, or will block others. So an approval turns one run into two:

```mermaid
sequenceDiagram
    participant M as Model
    participant G as Gatekeeper
    participant P as Person
    participant T as Refund service
    M->>G: refund(A-17, 400)
    G->>P: Request: refund $400 for A-17
    G-->>M: Needs approval, requested
    Note over M,G: The run ends, its state is saved
    P->>G: Approve, signed Ada
    Note over M,G: The run resumes
    M->>G: refund(A-17, 400)
    G->>T: refund(A-17, 400)
    T-->>M: ok
```

There are two ways to resume. Either you save the state of the run and continue it exactly where it stopped, as in
[module 05](../../05-memory-and-state/README.md), or the model gets a message ("approved, you can continue") and makes the call
again. The first is cleaner. The second is simpler, and it has a trap.

### The approval must fit the call

The trap: the model makes the call *again*. Is it the same call? Suppose that the approval is stored as "refunds for order A-17
are approved". Then the model, by mistake or because it was talked into it, asks for $4,000 the second time. The amount that was
approved is not the amount that is paid.

So tie the approval to the exact call, by taking a fingerprint of the name and all of the arguments:

```python
import hashlib
import json


def fingerprint(c: ToolCall) -> str:
    data = json.dumps([c.name, c.args], sort_keys=True)
    return hashlib.sha256(data.encode()).hexdigest()


class Approvals:
    def __init__(self, clock, ttl=300):
        self.clock, self.ttl, self.granted = clock, ttl, {}

    def grant(self, c, by):
        self.granted[fingerprint(c)] = (by, self.clock() + self.ttl)

    def use(self, c):
        by, expires = self.granted.pop(fingerprint(c), (None, 0))
        return by if self.clock() < expires else None


now = 0
approvals = Approvals(clock=lambda: now)
approvals.grant(call("refund", order="A-17", amount=400), by="ada")
print("other amount:", approvals.use(call("refund", order="A-17", amount=4000)))
print("same call:   ", approvals.use(call("refund", amount=400, order="A-17")))
print("once more:   ", approvals.use(call("refund", order="A-17", amount=400)))

approvals.grant(call("refund", order="A-17", amount=400), by="ada")
now = 301
print("too late:    ", approvals.use(call("refund", order="A-17", amount=400)))
```

```text
other amount: None
same call:    ada
once more:    None
too late:     None
```

Four properties, and each one closes a hole:

- **Exact:** covers this call and no similar one.
- **Single use:** `pop` removes it, so one approval pays one refund.
- **Limited in time:** the situation may have changed since. If the price or the balance matters, check it again at the moment
  of execution.
- **Signed:** you know who it was.

The approval must also come through a channel that the *model cannot write to*. If the model can call `approve()`, or if the
word "approved" in the conversation counts, an injected email can approve things. The button belongs in your user interface and
goes to your server, with the login of the person who pressed it.

And if the action is carried out and then the program crashes before it can record that, a retry could carry it out twice. An
**idempotency key**, for example the fingerprint of the approval, lets the refund service recognise the second attempt.
[Module 12](../../12-production/README.md) covers this.

## What the person sees

An approval is only worth as much as the information that it rests on. Compare:

> **The assistant wants to run a tool. Allow?** [Yes] [No]

> **Refund $400.00 to Ada Berg (card ending 1111)**
> Order A-17, paid $400.00 on 2 December, delivered 9 December
> Reason given by the assistant: "Customer reports a broken lamp. Photo attached."
> **Note:** Second refund for this customer this month. The request was written after reading an external email.
> [Approve] [Change amount] [Reject]

What makes the second one good:

- **The effect, in real terms**, taken from your database and the call itself. Do not let the *model* describe what it is going to
  do. A fooled model will describe it nicely. Label its explanation as its own.
- **What is unusual** about this request.
- **More than yes and no.** People often want to say "yes, but only $200", and this produces useful data too.
- **All of the arguments.** If you shorten a long command to one line, the interesting part will be in the piece that you cut
  off.

## Approval fatigue

Show somebody forty requests a day, of which forty are fine, and by the second week the hand is faster than the eye. OWASP lists
related problems as **Human-Agent Trust Exploitation** (ASI09): people rely too much on an agent that sounds sure, and attackers
can use that.

What helps:

- **Ask less.** Every category that never gets rejected should be a rule. Look at the data every month.
- **Contain instead of asking.** In a sandbox without a network, an agent can run a hundred commands without a single question.
  Ask once, at the point where the result leaves the sandbox.
- **Approve a plan instead of ten steps.** "I will change these three files and run the tests" is one decision that a person can
  think about. The gate then allows exactly those steps.
- **Group** small similar items: "Approve these 12 refunds, total $310", with the odd one shown at the top.
- **Test it.** Occasionally put a request into the queue that should be rejected, and see what happens. Tell the team that you do
  this.

Measure the rejection rate and the time per decision. If 100% is approved in under two seconds, no one is in the loop.

## Other places for a person

Approval before the action is only one form.

- **Review after the action**, with undo. This suits things that can be reversed, and is much faster. "Email will be sent in 30
  seconds [Undo]" is a cheap and effective control.
- **Escalation.** The agent recognises that it is out of its depth and hands over, with a summary, so that the customer does not
  have to repeat everything. Give it a tool for that, and make using it a success and not a failure.
- **Drafting.** The agent writes, and a person sends. For many products this is the best place to start, and it produces perfect
  training data: the difference between the draft and what was sent.
- **Sampling.** People look at 2% of finished cases. This is where new evals come from.

A sensible path for a new agent: start with drafts, move on to approval for everything, then to rules for the categories where the
rejection rate is close to zero, and keep sampling. Autonomy is earned with evidence, one category at a time.

## The audit log

For each decision, record the time, the tool, the full arguments, the outcome, who or what decided, and the trace id. Write entries
for denied calls too, since those are how you notice an attack. The log should be append-only and somewhere the agent cannot write
to. And it will hold personal data, so the next lesson applies to it.

## What goes wrong

- **The model is told "ask the user first" in the prompt**, and there is no gate. It mostly does.
- **"Always allow" as a button**, without saying what exactly: this command, or every command that begins with the same word? The
  second includes things that nobody had in mind.
- **A denied call that is tried again in another form.** The agent may not call `delete_file`, so it uses the shell. Tell the model
  clearly that the *action* was refused, and put the rule where every route passes.
- **Nobody is there.** It is Sunday. Decide what happens to requests that get no answer: they expire, and the customer is told.

## Check yourself

1. Why should an approval be tied to the exact arguments, and not only to the tool?
2. Your rejection rate for "send reply to customer" has been 0.1% for three months, over 5,000 requests. What are your options?
3. Where in the approval screen may text from the model appear, and how should it be labelled?
4. An agent with a shell asks for approval for each command. Users complain. What do you change?

<details>
<summary>Answers</summary>

1. The model makes the call after the approval, and may change the arguments, by mistake or because of an injection. Otherwise the
   person has signed a blank cheque.
2. The checks add little. Send automatically with a delay and an undo button, keep asking for the unusual ones (new recipients,
   promises of money), and review a sample. First make sure that the 0.1% was not due to people clicking without reading.
3. As its *reason*, clearly marked as the assistant's own words. The effect of the action must come from the call and your own
   data.
4. Run the commands in a sandbox where the harmless ones need no question. Ask only when something leaves the sandbox, or for a
   plan as a whole.

</details>

## Next

[Lab 03: Sandbox and approvals](../labs/lab03_sandbox_and_approvals/README.md), then
[Lesson 6: Privacy](06-privacy.md)

## Further reading

- [OWASP Top 10 for agentic applications](https://genai.owasp.org/top-10-for-agentic-applications-2026/): ASI02 and ASI09.
- [Demystifying evals for AI agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents): on human review as a
  part of measuring quality.
